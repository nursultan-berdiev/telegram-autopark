"""Операции с водителями: регистрация, карточка, увольнение, повторный наём."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.db.models import (
    Car,
    CarStatus,
    Driver,
    Invitation,
    InviteStatus,
    PaymentSchedule,
)
from app.domain import payments as payments_domain
from app.domain import photo_inspections as photo_domain
from app.domain.timeutil import aware_utc


def _now() -> datetime:
    return datetime.now(timezone.utc)


async def get_driver_by_tg(session: AsyncSession, tg_user_id: int) -> Driver | None:
    """Активный водитель по telegram id (уволенный доступа не имеет)."""
    return await session.scalar(
        select(Driver).where(
            Driver.tg_user_id == tg_user_id, Driver.active.is_(True)
        )
    )


async def get_driver(session: AsyncSession, driver_id: int) -> Driver | None:
    return await session.scalar(
        select(Driver).options(selectinload(Driver.car)).where(Driver.id == driver_id)
    )


async def active_by_car(
    session: AsyncSession, car_ids: list[int] | None = None
) -> dict[int, Driver]:
    """Работающий водитель каждой машины; car_ids=None — весь парк.

    Больше одного на машину не бывает: это держит частичный уникальный индекс
    uq_driver_active_car (active AND car_id IS NOT NULL).
    """
    query = select(Driver).where(Driver.car_id.is_not(None), Driver.active.is_(True))
    if car_ids is not None:
        if not car_ids:
            return {}
        query = query.where(Driver.car_id.in_(car_ids))
    return {driver.car_id: driver for driver in await session.scalars(query)}


async def list_drivers(session: AsyncSession, *, active: bool = True) -> list[Driver]:
    """Список водителей: работающие (active=True) или уволенные (active=False)."""
    result = await session.scalars(
        select(Driver)
        .options(selectinload(Driver.car))
        .where(Driver.active.is_(active))
        .order_by(Driver.full_name)
    )
    return list(result.all())


@dataclass(frozen=True)
class Stint:
    """Период, когда водитель ездил на машине; until=None — ездит сейчас."""

    driver_id: int
    since: datetime
    until: datetime | None


async def stints_by_car(session: AsyncSession) -> dict[int, list[Stint]]:
    """Кто и когда ездил на каждой машине — по использованным приглашениям.

    Отдельной истории закреплений нет, а машину водитель получает только по
    приглашению. Заведённых без него считаем на машине с даты создания записи.
    """
    drivers = {d.id: d for d in await session.scalars(select(Driver))}
    by_tg = {d.tg_user_id: d for d in drivers.values()}
    invitations = await session.scalars(
        select(Invitation).where(Invitation.status == InviteStatus.used)
    )
    starts = [
        (aware_utc(inv.created_at), inv.car_id, by_tg[inv.used_by].id)
        for inv in invitations
        if inv.used_by in by_tg
    ]
    invited = {(car_id, driver_id) for _, car_id, driver_id in starts}
    starts += [
        (aware_utc(d.created_at), d.car_id, d.id)
        for d in drivers.values()
        if d.active and d.car_id is not None and (d.car_id, d.id) not in invited
    ]
    starts.sort()

    result: dict[int, list[Stint]] = {}
    for i, (since, car_id, driver_id) in enumerate(starts):
        # Закончил, когда машину взял другой или сам он пересел на следующую.
        ends = [at for at, car, who in starts[i + 1 :] if car == car_id or who == driver_id][:1]
        fired_at = drivers[driver_id].fired_at
        if fired_at is not None and aware_utc(fired_at) >= since:
            ends.append(aware_utc(fired_at))
        result.setdefault(car_id, []).append(Stint(driver_id, since, min(ends, default=None)))
    return result


def driver_at(stints: list[Stint], moment: datetime) -> int | None:
    """Кто был за рулём в `moment`; None — машина в это время ни за кем не числилась."""
    at = aware_utc(moment)
    for stint in stints:
        if stint.since <= at and (stint.until is None or at < stint.until):
            return stint.driver_id
    return None


@dataclass
class DriverStats:
    total_paid: float
    payments_count: int
    by_car: list[payments_domain.CarPaid]


async def driver_stats(session: AsyncSession, driver_id: int) -> DriverStats:
    """Сколько водитель заплатил — всего и за каждую машину (история переживает увольнение)."""
    by_car = (await payments_domain.paid_by_car(session, driver_id)).get(driver_id, [])
    return DriverStats(
        total_paid=float(sum(row.total for row in by_car)),
        payments_count=sum(row.count for row in by_car),
        by_car=by_car,
    )


async def register_driver(
    session: AsyncSession,
    *,
    tg_user_id: int,
    full_name: str,
    phone: str,
    inn: str,
    selfie_file_id: str | None,
    selfie_path: str | None,
    car_id: int,
    commit: bool = True,
) -> Driver:
    """Регистрирует водителя и закрепляет машину (переводит её в occupied).

    Если этот telegram id уже есть в базе (уволенный водитель вернулся) —
    ОБНОВЛЯЕМ существующую запись, а не создаём новую: tg_user_id уникален,
    вставка упала бы с IntegrityError, и человек не смог бы устроиться заново.
    История его прошлых платежей при этом сохраняется.
    """
    driver = await session.scalar(
        select(Driver).where(Driver.tg_user_id == tg_user_id)
    )
    if driver is None:
        driver = Driver(tg_user_id=tg_user_id)
        session.add(driver)

    driver.full_name = full_name
    driver.phone = phone
    driver.inn = inn
    driver.selfie_file_id = selfie_file_id
    driver.selfie_path = selfie_path
    driver.car_id = car_id
    driver.active = True
    driver.fired_at = None

    car = await session.get(Car, car_id)
    if car is not None:
        car.status = CarStatus.occupied

    await session.flush()  # нужен driver.id для графика фотоконтроля
    # Наём (и повторный) начинает фотоконтроль заново: иначе вернувшийся водитель
    # получил бы просрочку по сроку из прошлой работы.
    await photo_domain.restart_schedule(session, driver.id, photo_domain.local_today(_now()))

    # commit=False — когда регистрация и гашение инвайта идут одной транзакцией.
    if commit:
        await session.commit()
    else:
        await session.flush()
    await session.refresh(driver)
    return driver


async def fire_driver(session: AsyncSession, driver: Driver) -> str | None:
    """Увольняет водителя: освобождает машину и останавливает график.

    Запись и платежи НЕ удаляются — водитель уходит в архив. Возвращает гос.
    номер освобождённой машины (или None).
    """
    plate: str | None = None
    if driver.car_id is not None:
        car = await session.get(Car, driver.car_id)
        if car is not None:
            car.status = CarStatus.free
            plate = car.plate
    driver.car_id = None
    driver.active = False
    driver.fired_at = _now()

    # График останавливаем — иначе продолжат идти напоминания и отчёты.
    schedule = await session.scalar(
        select(PaymentSchedule).where(PaymentSchedule.driver_id == driver.id)
    )
    if schedule is not None:
        schedule.active = False

    await session.commit()
    return plate
