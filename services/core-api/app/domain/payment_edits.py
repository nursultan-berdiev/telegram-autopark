"""Правка оплаты по чеку и «Пересчитать».

Чек мог распознаться неверно (1800 вместо 180). Админ исправляет сумму, а
график, просрочка и блокировка пересчитываются отдельной кнопкой — так решил
владелец: сразу видно, что правка ещё не применена.

Почему не replay «с нуля»: исходной точки графика в базе нет, а set_schedule
обнуляет счёт. Зато график зависит только от СУММЫ оплат с момента последней
установки условий (epoch_at): apply_payment копит credit и закрывает периоды,
и разбивка суммы на платежи результат не меняет. Поэтому правка — это разница
«стало − учтено»: плюс довносится как оплата, минус откатывает периоды назад.
Оплаты раньше epoch_at на текущий график не влияли — и их правка его не трогает.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Driver, Payment, PaymentSchedule
from app.domain import engine_enforcement as enforcement
from app.domain import schedules as sched
from app.domain.timeutil import aware_utc
from app.errors import DomainError, NotFound

# Больше суммы одной оплаты не бывает; ноль — не оплата, а удаление.
MAX_AMOUNT = Decimal("10000000")


def _money(value) -> Decimal:
    return sched._money(value)


def checked_amount(value) -> Decimal:
    amount = _money(value)
    if amount <= 0 or amount > MAX_AMOUNT:
        raise DomainError("сумма должна быть больше нуля и меньше 10 млн", status_code=422)
    return amount


def in_schedule(payment: Payment, schedule: PaymentSchedule) -> bool:
    """Учтена ли оплата в текущих условиях графика (принята после их установки)."""
    return aware_utc(payment.created_at) >= aware_utc(schedule.epoch_at or schedule.created_at)


async def edit_payment(
    session: AsyncSession,
    payment_id: int,
    *,
    fields: dict,
    actor: int,
    now: datetime | None = None,
) -> Payment:
    """Меняет сумму и/или дату оплаты. График НЕ трогает — для этого «Пересчитать»."""
    payment = await session.get(Payment, payment_id)
    if payment is None:
        raise NotFound("оплата не найдена")
    if "amount" in fields:
        if fields["amount"] is None:
            raise DomainError("сумма обязательна", status_code=422)
        new = checked_amount(fields["amount"])
        old = _money(payment.amount)
        if new != old:
            if payment.original_amount is None:
                payment.original_amount = old
            # applied_amount — сколько из оплаты уже учтено в графике. Вернули
            # сумму к учтённой — правки, ждущей пересчёта, больше нет.
            applied = _money(payment.applied_amount) if payment.applied_amount is not None else old
            payment.amount = new
            payment.applied_amount = None if new == applied else applied
    if "paid_at" in fields:
        payment.paid_at = fields["paid_at"]
    if "note" in fields:
        # Комментарий не деньги: applied_amount не трогаем, пересчёт не нужен.
        payment.note = (fields["note"] or "").strip() or None
    payment.edited_at = now or datetime.now(timezone.utc)
    payment.edited_by = actor
    await session.commit()
    await session.refresh(payment)
    return payment


@dataclass(frozen=True)
class RecalcResult:
    applied: int  # правок, учтённых в текущем графике
    outside: int  # правок оплат до текущих условий графика — на график не влияют
    delta: Decimal  # на сколько изменилась учтённая в графике сумма
    before: sched.ScheduleStatus | None
    after: sched.ScheduleStatus | None
    engine: str  # исход решения по блокировке (код)
    engine_text: str  # он же по-человечески


ENGINE_TEXT = {
    enforcement.BlockOutcome.armed.value: "Блокировка взведена: сработает, когда машина остановится с выключенным зажиганием.",
    enforcement.BlockOutcome.skipped_blocked.value: "Двигатель уже заблокирован — так и остаётся.",
    enforcement.BlockOutcome.skipped_inflight.value: "Команда блокировки уже в работе — новую не отправляли.",
    enforcement.BlockOutcome.skipped_locked.value: "Машину сейчас обрабатывает плановая проверка — решение примет она.",
    enforcement.BlockOutcome.not_applicable.value: "Просрочки на момент проверки уже нет — блокировать не нужно.",
    enforcement.BlockOutcome.no_tracker.value: "Просрочка есть, но трекер к машине не привязан — заблокировать нечем.",
    enforcement.ReleaseOutcome.no_system_block.value: "Блокировки за неоплату нет — ничего снимать не нужно.",
    enforcement.ReleaseOutcome.still_applies.value: "Просрочка остаётся — блокировка за неоплату сохраняется.",
    enforcement.ReleaseOutcome.hold.value: "Нет данных для решения — блокировку не трогали.",
    enforcement.ReleaseOutcome.disarmed.value: "Взведённая блокировка отменена: просрочки больше нет.",
    enforcement.ReleaseOutcome.unblock_failed.value: "Просрочки нет, но разблокировка не дошла до трекера — смотрите алерты.",
    enforcement.ReleaseOutcome.unblocked.value: "Просрочки нет — двигатель разблокирован.",
    enforcement.ReleaseOutcome.locked.value: "Машину сейчас обрабатывает плановая проверка — решение примет она.",
    "no-car": "У водителя нет машины — блокировку решать не для чего.",
    "no-schedule": "Активного графика нет — по оплатам двигатель не блокируется.",
}


async def engine_decision(session: AsyncSession, driver: Driver, now: datetime) -> str:
    """Решение по блокировке за неоплату для текущей машины водителя.

    Ручной блок админа автоматика не снимает (у его команды source=manual).
    """
    if not driver.active or driver.car_id is None:
        return "no-car"
    overdue = await enforcement.car_payment_overdue(session, driver.car_id, now)
    if overdue is None:
        return "no-schedule"
    if overdue:
        outcome = await enforcement.enforce_overdue_block(session, car_id=driver.car_id, now=now)
    else:
        outcome = await enforcement.release_if_paid(session, car_id=driver.car_id, now=now)
    await session.commit()
    return outcome.value


async def pending_count(session: AsyncSession, driver_id: int) -> int:
    rows = await session.scalars(
        select(Payment.id).where(Payment.driver_id == driver_id, Payment.applied_amount.is_not(None))
    )
    return len(list(rows))


async def recalculate(session: AsyncSession, driver_id: int, now: datetime | None = None) -> RecalcResult:
    """Применить правки оплат к графику и заново решить блокировку."""
    now = now or datetime.now(timezone.utc)
    driver = await session.get(Driver, driver_id)
    if driver is None:
        raise NotFound("водитель не найден")
    schedule = await sched.get_schedule(session, driver_id, lock=True)
    before = sched.schedule_status(schedule, now) if schedule else None

    pending = list(
        await session.scalars(
            select(Payment).where(Payment.driver_id == driver_id, Payment.applied_amount.is_not(None))
        )
    )
    delta = Decimal("0.00")
    applied = outside = 0
    for payment in pending:
        diff = _money(payment.amount) - _money(payment.applied_amount)
        if schedule is not None and in_schedule(payment, schedule):
            delta += diff
            applied += 1
        else:
            outside += 1
        payment.applied_amount = None

    if schedule is not None and delta > 0:
        await sched.apply_payment(session, schedule, delta, commit=False)
    elif schedule is not None and delta < 0:
        sched.unapply_amount(schedule, -delta)
    # График и признаки правок фиксируем ДО команд на реле: разблокировка уходит
    # по сети, и её сбой не должен откатывать уже исправленные деньги.
    await session.commit()
    if schedule is not None:
        await session.refresh(schedule)
    after = sched.schedule_status(schedule, now) if schedule else None

    engine = await engine_decision(session, driver, now)
    return RecalcResult(
        applied=applied, outside=outside, delta=delta, before=before, after=after,
        engine=engine, engine_text=ENGINE_TEXT.get(engine, engine),
    )
