"""Выборки для кнопочных отчётов владельца (FR-RPT-1..3)."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.db.models import Car, Driver, Payment, PaymentSchedule
from app.domain import payments as payments_domain
from app.domain.schedules import due_summary, fmt_money, schedule_status

# Строка водителя без машины и без оплат: в выписке он всё равно есть.
_NO_PAYMENTS = payments_domain.CarPaid(None, None, False, 0, Decimal(0))


@dataclass
class DriverTotal:
    driver_id: int
    name: str
    car_id: int | None
    car_plate: str
    is_current: bool  # ездит на ней сейчас
    total: float
    count: int


@dataclass
class CarTotal:
    car_id: int
    plate: str
    total: float
    count: int


@dataclass
class UpcomingItem:
    driver_id: int
    name: str
    car_plate: str
    amount: float  # сумма за период
    next_due: datetime  # крайний срок текущего периода
    car_id: int | None = None
    remaining_current: float = 0.0  # сколько ещё до закрытия текущего периода
    debt_now: float = 0.0  # долг на момент запроса (0, если не просрочен)
    overdue_periods: int = 0
    overdue_days: int = 0
    is_overdue: bool = False
    summary: str = ""  # готовая человекочитаемая сводка состояния


async def cars_with_drivers(session: AsyncSession) -> list[Car]:
    """Все машины с подгруженным водителем (FR-RPT-1)."""
    result = await session.scalars(
        select(Car).options(selectinload(Car.driver)).order_by(Car.id)
    )
    return list(result.all())


async def upcoming_payments(
    session: AsyncSession, now: datetime | None = None
) -> list[UpcomingItem]:
    """Водители с активным графиком, отсортированные по ближайшей дате (FR-RPT-2).

    Самые просроченные (с самой ранней датой) идут первыми. По каждому водителю
    считается статус: просрочка (дни/периоды), долг и остаток текущего периода.
    """
    rows = await session.execute(
        select(PaymentSchedule, Driver, Car)
        .join(Driver, PaymentSchedule.driver_id == Driver.id)
        .join(Car, Driver.car_id == Car.id, isouter=True)
        .where(PaymentSchedule.active.is_(True))
        .order_by(PaymentSchedule.next_due_date)
    )
    items: list[UpcomingItem] = []
    for schedule, driver, car in rows.all():
        st = schedule_status(schedule, now)
        items.append(
            UpcomingItem(
                driver_id=driver.id,
                name=driver.full_name,
                car_plate=car.plate if car else "—",
                car_id=car.id if car else None,
                amount=float(st.amount),
                next_due=st.next_due_date,
                remaining_current=float(st.remaining_current),
                debt_now=float(st.debt_now),
                overdue_periods=st.overdue_periods,
                overdue_days=st.overdue_days,
                is_overdue=st.is_overdue,
                summary=due_summary(st),
            )
        )
    return items


async def statement_by_driver(session: AsyncSession) -> list[DriverTotal]:
    """Выписка по водителям: отдельная строка на каждую машину, текущая первой (FR-RPT-3)."""
    by_car = await payments_domain.paid_by_car(session)
    drivers = await session.execute(
        select(Driver.id, Driver.full_name).order_by(Driver.full_name, Driver.id)
    )
    return [
        DriverTotal(
            driver_id=driver_id,
            name=name,
            car_id=row.car_id,
            car_plate=row.plate or "—",
            is_current=row.is_current,
            total=float(row.total),
            count=row.count,
        )
        for driver_id, name in drivers.all()
        for row in by_car.get(driver_id, [_NO_PAYMENTS])
    ]


async def build_snapshot(session: AsyncSession) -> str:
    """Компактный текстовый снимок состояния автопарка для ИИ-ассистента (FR-AI-6/7)."""
    cars = await cars_with_drivers(session)
    upcoming = await upcoming_payments(session)
    by_driver = await statement_by_driver(session)

    free = sum(1 for c in cars if c.driver is None)
    occupied = len(cars) - free

    lines: list[str] = [
        f"Всего машин: {len(cars)} (занято: {occupied}, свободно: {free}).",
        "",
        "Машины:",
    ]
    for c in cars:
        who = c.driver.full_name if c.driver else "свободна"
        lines.append(f"- {c.plate}: {who}")

    # В день срока просрочки ещё нет — считаем со следующего дня.
    overdue_items = [it for it in upcoming if it.overdue_days >= 1]
    overdue_count = len(overdue_items)
    total_debt = sum(it.debt_now for it in overdue_items)
    lines += [
        "",
        f"Графики платежей (в просрочке: {overdue_count}, "
        f"суммарный долг: {fmt_money(total_debt)}):",
    ]
    if upcoming:
        for it in upcoming:
            lines.append(
                f"- {it.name} ({it.car_plate}): период {fmt_money(it.amount)}, "
                f"{it.summary}"
            )
    else:
        lines.append("- нет назначенных графиков")

    lines += ["", "Суммы оплат по водителям (за каждую машину отдельно):"]
    for r in by_driver:
        lines.append(f"- {r.name} ({r.car_plate}): всего {r.total} за {r.count} платеж.")

    return "\n".join(lines)


async def statement_by_car(session: AsyncSession) -> list[CarTotal]:
    """Выписка по оплатам в разрезе машин (FR-RPT-3)."""
    rows = await session.execute(
        select(
            Car,
            func.coalesce(func.sum(Payment.amount), 0),
            func.count(Payment.id),
        )
        .join(Payment, Payment.car_id == Car.id, isouter=True)
        .group_by(Car.id)
        .order_by(Car.plate)
    )
    return [
        CarTotal(car_id=car.id, plate=car.plate, total=float(total), count=int(count))
        for car, total, count in rows.all()
    ]


@dataclass
class TodayPayment:
    driver_id: int
    name: str
    car_id: int | None
    car_plate: str | None
    due_at: datetime | None  # срок по графику; None — графика нет
    amount_due: float | None
    paid_today: float
    debt_now: float
    overdue_days: int
    status: str  # paid | partial | unpaid


_STATUS_ORDER = {"unpaid": 0, "partial": 1, "paid": 2}


async def today_payments(session: AsyncSession, now: datetime, tz: str) -> list[TodayPayment]:
    """Кто должен заплатить сегодня и заплатил ли — для дашборда.

    Должен — тот, у кого срок по графику сегодня или уже прошёл. Плюс все, кто
    сегодня заплатил: после оплаты срок уезжает вперёд, и без этого водитель
    пропал бы из списка в момент, когда заплатил. Сначала не платившие.
    """
    paid: dict[int, tuple[str | None, str | None, float]] = {}
    for driver_id, name, plate, amount in await payments_domain.paid_today(session, tz, now=now):
        _, _, before = paid.get(driver_id, (None, None, 0.0))
        paid[driver_id] = (name, plate, before + amount)  # мог платить за две машины
    today = now.astimezone(ZoneInfo(tz)).date()
    # У уволенного график может остаться активным — должником он уже не считается.
    working = set(await session.scalars(select(Driver.id).where(Driver.active.is_(True))))

    rows: list[TodayPayment] = []
    for it in await upcoming_payments(session, now):
        if it.driver_id not in working:
            continue
        got = paid.pop(it.driver_id, None)
        due_today = it.is_overdue or it.next_due.astimezone(ZoneInfo(tz)).date() <= today
        if not (due_today or got):
            continue
        if got is None:
            status = "unpaid"
        elif it.is_overdue or (due_today and it.remaining_current > 0):
            status = "partial"
        else:
            status = "paid"
        rows.append(TodayPayment(
            driver_id=it.driver_id, name=it.name, car_id=it.car_id,
            car_plate=None if it.car_plate == "—" else it.car_plate,
            due_at=it.next_due, amount_due=it.amount, paid_today=got[2] if got else 0.0,
            debt_now=it.debt_now, overdue_days=it.overdue_days, status=status,
        ))
    # Заплатили сегодня, но графика нет — тоже «оплатил».
    for driver_id, (name, plate, amount) in paid.items():
        rows.append(TodayPayment(
            driver_id=driver_id, name=name or "—", car_id=None, car_plate=plate, due_at=None,
            amount_due=None, paid_today=amount, debt_now=0.0, overdue_days=0, status="paid",
        ))
    rows.sort(key=lambda r: (_STATUS_ORDER[r.status], -r.overdue_days, r.name))
    return rows
