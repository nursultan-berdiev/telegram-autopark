"""Графики платежей: гибкая периодичность, частичная оплата, просрочка.

FR-SCH-1..5 + открытый вопрос §92 (просрочка/частичная оплата).

Семантика (ленивая, без фонового планировщика):
- `amount` — сумма за один период; `next_due_date` — крайний срок текущего
  (ещё не закрытого) периода; `paid_in_period` — сколько уже внесено в счёт
  этого периода (частичная оплата).
- Оплата накапливается в `paid_in_period`; как только набран полный `amount`,
  период закрывается и `next_due_date` сдвигается на период. Переплата
  переносится дальше и может закрыть сразу несколько периодов.
- Просрочка считается на момент запроса: сколько крайних сроков уже наступило
  и не закрыто. Долг = остаток текущего периода + полные суммы остальных
  наступивших периодов.
- Воскресенье — выходной: за него не платят, срок на него не падает (переносится
  на понедельник) и в дни просрочки оно не идёт. В БД лежит плановая дата, а
  перенос считается при чтении — иначе ежемесячный график навсегда съезжал бы
  с числа месяца.
"""
from __future__ import annotations

import calendar
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import PaymentSchedule, SchedulePeriod
from app.domain.timeutil import aware_utc, to_park_tz

_CENT = Decimal("0.01")
# Защита от зацикливания при подсчёте наступивших периодов (advance всегда
# двигает дату вперёд минимум на день, но предел оставляем на всякий случай).
_MAX_PERIODS = 100_000
# Выходной автопарка в терминах date.weekday(): пн=0 … вс=6.
DAY_OFF = 6
# Платёж принимают до 22:00 дня срока — тогда же срабатывает блокировка за неоплату.
DUE_HOUR = 22


# Деньги приходят из разных источников: float от ИИ, Decimal из БД, str из ввода.
Money = Decimal | float | int | str


def _money(value: Money) -> Decimal:
    """Приводит число к деньгам с 2 знаками."""
    return Decimal(str(value)).quantize(_CENT, rounding=ROUND_HALF_UP)


def _aware(dt: datetime) -> datetime:
    """Гарантирует tz-aware datetime (в БД/SQLite дата может быть naive)."""
    return aware_utc(dt)


def _is_day_off(dt: datetime) -> bool:
    """День недели — по часовому поясу парка, а не по UTC."""
    return to_park_tz(dt).weekday() == DAY_OFF


def due_moment(dt: datetime) -> datetime:
    """Крайний срок того дня парка, на который приходится `dt`."""
    local = to_park_tz(dt).replace(hour=DUE_HOUR, minute=0, second=0, microsecond=0)
    return local.astimezone(timezone.utc)


def effective_due_date(due: datetime) -> datetime:
    """Фактический срок: плановая дата на воскресенье переносится на понедельник."""
    due = _aware(due)
    return due + timedelta(days=1) if _is_day_off(due) else due


def _add_working_days(dt: datetime, days: int) -> datetime:
    """Отсчитывает `days` дней вперёд, не считая воскресений."""
    for _ in range(days):
        dt += timedelta(days=1)
        if _is_day_off(dt):
            dt += timedelta(days=1)
    return dt


def _overdue_days(due: datetime, now: datetime) -> int:
    """Дни просрочки по календарю парка без воскресений; в день срока — ноль.

    Не заплатил в субботу: в воскресенье просрочка 1 день, в понедельник всё
    ещё 1 — выходной её не наращивает.
    """
    due_day = to_park_tz(due).date()
    elapsed = (to_park_tz(now).date() - due_day).days
    if elapsed < 1:
        return 0
    days_off = sum(
        (due_day + timedelta(days=k)).weekday() == DAY_OFF for k in range(1, elapsed + 1)
    )
    return max(elapsed - days_off, 1)


def fmt_money(value: Money) -> str:
    """Единообразное отображение суммы (например, 1500.00)."""
    return f"{_money(value):.2f}"


def add_months(dt: datetime, months: int) -> datetime:
    """Прибавляет календарные месяцы с корректировкой конца месяца."""
    month_index = dt.month - 1 + months
    year = dt.year + month_index // 12
    month = month_index % 12 + 1
    day = min(dt.day, calendar.monthrange(year, month)[1])
    return dt.replace(year=year, month=month, day=day)


def advance_due_date(
    current: datetime, period: SchedulePeriod, interval_days: int | None
) -> datetime:
    """Вычисляет следующую плановую дату платежа от текущей по периодичности.

    Дневные периоды считаются в рабочих днях от фактического срока: за
    воскресенье не платят. Неделя и месяц идут от плановой даты, чтобы перенос
    с воскресенья не сдвигал график.
    """
    if period is SchedulePeriod.daily:
        return _add_working_days(effective_due_date(current), 1)
    if period is SchedulePeriod.weekly:
        return current + timedelta(days=7)
    if period is SchedulePeriod.monthly:
        return add_months(current, 1)
    if period is SchedulePeriod.custom:
        return _add_working_days(effective_due_date(current), interval_days or 1)
    raise ValueError(f"Неизвестная периодичность: {period}")


def _sub_working_days(dt: datetime, days: int) -> datetime:
    """Обратный шаг к `_add_working_days`: назад на `days` дней без воскресений."""
    for _ in range(days):
        dt -= timedelta(days=1)
        if _is_day_off(dt):
            dt -= timedelta(days=1)
    return dt


def retreat_due_date(
    current: datetime, period: SchedulePeriod, interval_days: int | None
) -> datetime:
    """Обратный шаг к `advance_due_date`: срок предыдущего периода.

    Для дневных периодов шаг вперёд из полученной даты возвращает ровно
    `current` (воскресенье назад перепрыгиваем так же, как вперёд). Месяц с
    обрезкой конца (31.01 → 28.02) точно не обращается: назад от 28.02 будет
    28.01 — для просрочки и долга это тот же срок.
    """
    if period is SchedulePeriod.daily:
        return _sub_working_days(_aware(current), 1)
    if period is SchedulePeriod.weekly:
        return current - timedelta(days=7)
    if period is SchedulePeriod.monthly:
        return add_months(current, -1)
    if period is SchedulePeriod.custom:
        return _sub_working_days(_aware(current), interval_days or 1)
    raise ValueError(f"Неизвестная периодичность: {period}")


def open_dues(
    next_due: datetime,
    now: datetime,
    period: SchedulePeriod,
    interval_days: int | None,
) -> tuple[list[datetime], datetime]:
    """Наступившие незакрытые сроки (<= now) и первый ещё не наступивший плановый."""
    now = _aware(now)
    d = _aware(next_due)
    passed: list[datetime] = []
    while effective_due_date(d) <= now and len(passed) < _MAX_PERIODS:
        passed.append(effective_due_date(d))
        d = advance_due_date(d, period, interval_days)
    return passed, d


def period_label(period: SchedulePeriod, interval_days: int | None = None) -> str:
    labels = {
        SchedulePeriod.daily: "ежедневно",
        SchedulePeriod.weekly: "еженедельно",
        SchedulePeriod.monthly: "ежемесячно",
    }
    if period is SchedulePeriod.custom:
        return f"каждые {interval_days} дн."
    return labels.get(period, str(period))


@dataclass
class ScheduleStatus:
    """Состояние графика на момент `now` (расчётное, без мутаций)."""

    next_due_date: datetime
    amount: Decimal  # сумма за период
    paid_in_period: Decimal  # внесено в текущий период
    remaining_current: Decimal  # сколько ещё нужно, чтобы закрыть текущий период
    overdue_periods: int  # сколько сроков наступило и не закрыто (0 — не просрочен)
    overdue_days: int  # на сколько дней просрочен ближайший срок
    debt_now: Decimal  # сколько нужно внести сейчас, чтобы не быть в просрочке
    is_overdue: bool
    debt_dates: list[date]  # за какие сроки долг
    clear_due_date: datetime  # ближайший ещё не наступивший срок


@dataclass
class ApplyResult:
    """Итог применения платежа к графику."""

    periods_closed: int  # сколько полных периодов закрыл платёж
    paid_in_period: Decimal  # остаток-предоплата текущего периода после платежа
    remaining_current: Decimal  # сколько ещё до закрытия текущего периода
    next_due_date: datetime


def schedule_status(
    schedule: PaymentSchedule, now: datetime | None = None
) -> ScheduleStatus:
    """Ленивый расчёт просрочки/долга по графику на момент `now`."""
    if now is None:
        now = datetime.now(timezone.utc)
    amount = _money(schedule.amount)
    paid = _money(schedule.paid_in_period)
    # Переплата на неактивном графике не должна давать отрицательный остаток.
    remaining_current = max(amount - paid, Decimal("0.00"))
    next_due = effective_due_date(schedule.next_due_date)

    passed, upcoming = open_dues(
        schedule.next_due_date, now, schedule.period, schedule.interval_days
    )
    overdue_periods = len(passed)
    is_overdue = overdue_periods >= 1
    if is_overdue:
        debt_now = remaining_current + (overdue_periods - 1) * amount
        overdue_days = _overdue_days(next_due, _aware(now))
    else:
        debt_now = Decimal("0.00")
        overdue_days = 0

    return ScheduleStatus(
        next_due_date=next_due,
        amount=amount,
        paid_in_period=paid,
        remaining_current=remaining_current,
        overdue_periods=overdue_periods,
        overdue_days=overdue_days,
        debt_now=_money(debt_now),
        is_overdue=is_overdue,
        debt_dates=[to_park_tz(d).date() for d in passed],
        clear_due_date=effective_due_date(upcoming),
    )


def due_summary(st: ScheduleStatus) -> str:
    """Компактная сводка состояния графика для отчётов и снимка ИИ.

    Разводит «срок наступил сегодня» и «просрочен N дней» — это разные вещи.
    """
    if st.is_overdue:
        if st.overdue_days >= 1:
            return f"просрочен {st.overdue_days} дн., долг {fmt_money(st.debt_now)}"
        return f"срок сегодня, к оплате {fmt_money(st.debt_now)}"
    if st.remaining_current <= 0:
        return f"оплачен, след. платёж {st.next_due_date:%d.%m.%Y}"
    if st.remaining_current < st.amount:
        return (
            f"частично оплачен, остаток {fmt_money(st.remaining_current)} "
            f"к {st.next_due_date:%d.%m.%Y}"
        )
    return f"след. платёж {st.next_due_date:%d.%m.%Y}"


async def get_schedule(
    session: AsyncSession, driver_id: int, *, lock: bool = False
) -> PaymentSchedule | None:
    """График водителя; lock=True — для записи: оплата и перенос срока могут встретиться."""
    query = select(PaymentSchedule).where(PaymentSchedule.driver_id == driver_id)
    return await session.scalar(query.with_for_update() if lock else query)


async def set_schedule(
    session: AsyncSession,
    *,
    driver_id: int,
    period: SchedulePeriod,
    interval_days: int | None,
    amount: float,
    next_due_date: datetime,
) -> PaymentSchedule:
    """Создаёт или обновляет график водителя (у водителя один график).

    Новые условия обнуляют накопленную частичную оплату — отсчёт начинается
    заново от указанной суммы и даты первого платежа. Если у действующего графика
    поменялась только дата, это перенос срока: внесённое остаётся.
    """
    schedule = await get_schedule(session, driver_id, lock=True)
    only_date = (
        schedule is not None
        and schedule.active
        and schedule.period is period
        and schedule.interval_days == interval_days
        and _money(schedule.amount) == _money(amount)
    )
    if schedule is None:
        schedule = PaymentSchedule(driver_id=driver_id)
        session.add(schedule)
    schedule.next_due_date = next_due_date
    if not only_date:
        schedule.period = period
        schedule.interval_days = interval_days
        schedule.amount = amount
        schedule.paid_in_period = 0
        schedule.active = True
        # Новые условия — новый отсчёт: оплаты до этого момента график не трогают.
        schedule.epoch_at = datetime.now(timezone.utc)
    await session.commit()
    await session.refresh(schedule)
    return schedule


def unapply_amount(schedule: PaymentSchedule, amount: Money) -> int:
    """Обратное к `apply_payment`: убрать из графика ранее засчитанную сумму.

    Нужен, когда оплату записали больше, чем заплатили (чек распознан как 1800,
    а было 180): закрытые лишней суммой периоды открываются обратно, срок
    возвращается назад. Возвращает число вновь открытых периодов. Неактивный
    график срок не двигал — у него только уменьшаем накопленное.
    """
    period_amount = _money(schedule.amount)
    credit = _money(schedule.paid_in_period) - _money(amount)
    reopened = 0
    if schedule.active and period_amount > 0:
        while credit < 0 and reopened < _MAX_PERIODS:
            credit += period_amount
            schedule.next_due_date = retreat_due_date(
                schedule.next_due_date, schedule.period, schedule.interval_days
            )
            reopened += 1
    schedule.paid_in_period = max(credit, Decimal("0.00"))
    return reopened


async def apply_payment(
    session: AsyncSession,
    schedule: PaymentSchedule,
    paid_amount: Money,
    *,
    commit: bool = True,
) -> ApplyResult:
    """Засчитывает оплату: копит частичную, закрывает полные периоды, сдвигает срок.

    Переплата закрывает несколько периодов подряд. Остаток (< amount) остаётся
    предоплатой следующего периода. Неактивный график только копит внесённое,
    срок не двигает.
    """
    amount = _money(schedule.amount)
    credit = _money(schedule.paid_in_period) + _money(paid_amount)
    periods = 0

    if schedule.active and amount > 0:
        while credit >= amount and periods < _MAX_PERIODS:
            credit -= amount
            schedule.next_due_date = advance_due_date(
                schedule.next_due_date, schedule.period, schedule.interval_days
            )
            periods += 1

    schedule.paid_in_period = credit
    # commit=False — платёж и график должны лечь одной транзакцией.
    if commit:
        await session.commit()
    else:
        await session.flush()
    return ApplyResult(
        periods_closed=periods,
        paid_in_period=credit,
        remaining_current=max(amount - credit, Decimal("0.00")),
        next_due_date=effective_due_date(schedule.next_due_date),
    )
