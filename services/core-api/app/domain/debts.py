"""Долг водителя руками админа: «Отложить», «Долга нет» и оплата наличными."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.db.models import Driver, Payment, PaymentSchedule, PaymentStatus
from app.domain import payment_edits
from app.domain import schedules as sched
from app.domain.timeutil import aware_utc
from app.errors import DomainError, NotFound

CASH = "cash"  # payments.receipt_kind: записано админом, чека нет
MAX_POSTPONE_DAYS = 60  # дальше — скорее опечатка в дате, чем отсрочка


@dataclass(frozen=True)
class ScheduleChange:
    """Было → стало и что решили по двигателю."""

    before: sched.ScheduleStatus | None
    after: sched.ScheduleStatus | None
    engine: str
    engine_text: str


async def _driver(session: AsyncSession, driver_id: int) -> Driver:
    driver = await session.get(Driver, driver_id)
    if driver is None:
        raise NotFound(f"водитель {driver_id} не найден")
    return driver


def _status(schedule: PaymentSchedule | None, now: datetime) -> sched.ScheduleStatus | None:
    return sched.schedule_status(schedule, now) if schedule is not None and schedule.active else None


async def _finish(
    session: AsyncSession,
    driver: Driver,
    schedule: PaymentSchedule | None,
    before: sched.ScheduleStatus | None,
    now: datetime,
) -> ScheduleChange:
    # Деньги фиксируем до команды на реле: её сбой не должен их откатывать.
    await session.commit()
    if schedule is not None:
        await session.refresh(schedule)
    after = _status(schedule, now)
    engine = await payment_edits.engine_decision(session, driver, now)
    return ScheduleChange(before, after, engine, payment_edits.ENGINE_TEXT.get(engine, engine))


async def move_due(
    session: AsyncSession, driver_id: int, *, due_on: date | None, now: datetime
) -> ScheduleChange:
    """Переносит срок вперёд: на день `due_on`, а без него — на ближайший ненаступивший.

    Пропущенные дни не начисляются, внесённая часть остаётся в графике.
    """
    driver = await _driver(session, driver_id)
    schedule = await sched.get_schedule(session, driver_id, lock=True)
    before = _status(schedule, now) if driver.active else None
    if before is None:
        raise DomainError("у водителя нет действующего графика", status_code=409)

    if due_on is None:
        if not before.is_overdue:
            raise DomainError("долга по графику нет", status_code=409)
        _, due = sched.open_dues(
            schedule.next_due_date, now, schedule.period, schedule.interval_days
        )
    else:
        due = sched.due_moment(datetime.combine(due_on, time(12), ZoneInfo(settings.timezone)))
        if due <= max(now, before.next_due_date):
            raise DomainError("перенести срок можно только на более поздний день", status_code=422)
        if due > now + timedelta(days=MAX_POSTPONE_DAYS):
            raise DomainError(f"отложить можно не дальше {MAX_POSTPONE_DAYS} дней", status_code=422)
    schedule.next_due_date = due
    return await _finish(session, driver, schedule, before, now)


async def add_cash(
    session: AsyncSession,
    driver_id: int,
    *,
    amount: sched.Money,
    paid_at: datetime | None,
    note: str | None,
    actor: int,
    now: datetime,
) -> tuple[Payment, ScheduleChange]:
    """Записывает наличные и засчитывает их в график так же, как оплату по чеку."""
    driver = await _driver(session, driver_id)
    value = payment_edits.checked_amount(amount)
    if paid_at is not None and aware_utc(paid_at) > now + timedelta(minutes=5):
        raise DomainError("дата оплаты не может быть в будущем", status_code=422)
    # Уволенный может донести долг: машины за ним уже нет, берём ту, за которую платил.
    car_id = driver.car_id or await session.scalar(
        select(Payment.car_id)
        .where(Payment.driver_id == driver_id, Payment.car_id.is_not(None))
        .order_by(Payment.id.desc())
        .limit(1)
    )
    payment = Payment(
        driver_id=driver_id,
        car_id=car_id,
        amount=value,
        paid_at=paid_at or now,
        receipt_kind=CASH,
        status=PaymentStatus.confirmed,
        note=(note or "").strip() or None,
        created_by=actor,
        created_at=now,
    )
    session.add(payment)
    schedule = await sched.get_schedule(session, driver_id, lock=True)
    before = _status(schedule, now)
    if schedule is not None:
        await sched.apply_payment(session, schedule, value, commit=False)
    change = await _finish(session, driver, schedule, before, now)
    await session.refresh(payment)
    return payment, change


async def delete_cash(
    session: AsyncSession, payment_id: int, *, now: datetime
) -> tuple[Payment, ScheduleChange]:
    """Убирает ошибочно записанные наличные и возвращает их сумму в долг."""
    payment = await session.get(Payment, payment_id)
    if payment is None:
        raise NotFound("оплата не найдена")
    if payment.receipt_kind != CASH:
        raise DomainError("удалить можно только наличные, записанные в админке", status_code=409)
    driver = await _driver(session, payment.driver_id)
    schedule = await sched.get_schedule(session, payment.driver_id, lock=True)
    before = _status(schedule, now)
    if schedule is not None and payment_edits.in_schedule(payment, schedule):
        counted = payment.applied_amount if payment.applied_amount is not None else payment.amount
        sched.unapply_amount(schedule, counted)
    await session.delete(payment)
    return payment, await _finish(session, driver, schedule, before, now)
