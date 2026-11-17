"""Роутер cars: справочник автопарка (см. plan/03)."""
from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal

from fastapi import APIRouter, Depends, UploadFile
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import require_core, require_perm
from app.db.models import (
    Car,
    CarStatus,
    Command,
    Driver,
    Fine,
    MaintenanceItem,
    Telemetry,
)
from app.db.session import get_session
from app.domain import car_overview
from app.domain import cars as cars_service
from app.domain import drivers as drivers_service
from app.domain import edits
from app.errors import Conflict, NotFound
from app.routers._dto import file_rev
from app.routers.media import store_photo
from contracts import CarCreate, CarDTO, CarOverviewDTO, CarUpdate

router = APIRouter()


def _utc(dt: datetime | None) -> datetime | None:
    # SQLite в тестах отдаёт naive datetime — приводим к UTC для контракта.
    if dt is not None and dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


def _car_dto(car: Car, driver: Driver | None) -> CarDTO:
    return CarDTO(
        id=car.id,
        plate=car.plate,
        model=car.model,
        status=car.status.value,
        photo_file_id=car.photo_file_id,
        photo_path=car.photo_path,
        created_at=_utc(car.created_at),
        driver_id=driver.id if driver else None,
        driver_name=driver.full_name if driver else None,
        photo_rev=file_rev(car.photo_file_id),
        year=car.year,
        color=car.color,
        vin=car.vin,
        sts_number=car.sts_number,
        registered_owner=car.registered_owner,
        fuel_type=car.fuel_type,
        transmission=car.transmission,
        osago_until=car.osago_until,
        note=car.note,
    )


@router.get("", response_model=list[CarDTO])
async def list_cars(
    free: bool = False,
    session: AsyncSession = Depends(get_session),
    _: str = Depends(require_core),
) -> list[CarDTO]:
    cars = (
        await cars_service.list_free_cars(session)
        if free
        else await cars_service.list_cars(session)
    )
    drivers = await drivers_service.active_by_car(session, [c.id for c in cars])
    return [_car_dto(c, drivers.get(c.id)) for c in cars]


def _overview_dto(card: car_overview.CarCard) -> CarOverviewDTO:
    """Карточка домена → DTO; время приводим к UTC, как во всех ответах API."""
    car, driver, paid, schedule = card.car, card.driver, card.last_payment, card.schedule
    return CarOverviewDTO(
        id=car.id,
        plate=car.plate,
        model=car.model,
        status=car.status.value,
        has_photo=bool(car.photo_file_id),
        photo_rev=file_rev(car.photo_file_id),
        driver_id=driver.id if driver else None,
        driver_name=driver.full_name if driver else None,
        last_payment_at=_utc(paid.paid_at or paid.created_at) if paid else None,
        last_payment_amount=paid.amount if paid else None,
        next_payment_due=_utc(schedule.next_due) if schedule else None,
        payment_overdue_days=schedule.overdue_days if schedule else 0,
        payment_debt=schedule.debt_now if schedule else Decimal(0),
        online=card.online,
        engine_blocked=bool(card.state and card.state.engine_blocked),
        block_status=card.block.status.value if card.block else None,
        block_source=card.block.source if card.block else None,
        last_inspection_at=_utc(card.last_inspection_at),
        inspection_due_on=card.photo.next_due_on if card.photo else None,
        inspection_overdue_days=card.photo.overdue_days if card.photo else 0,
        inspection_days_left=card.inspection_days_left,
        unpaid_fines=card.unpaid_fines,
        open_alerts=card.open_alerts,
    )


# Регистрируется выше /{car_id}: иначе «overview» попал бы в car_id и дал 422.
@router.get("/overview", response_model=list[CarOverviewDTO])
async def overview(
    session: AsyncSession = Depends(get_session),
    _: str = Depends(require_core),
) -> list[CarOverviewDTO]:
    """Главная админки: по карточке на машину одним запросом."""
    cards = await car_overview.cards(session, datetime.now(timezone.utc))
    return [_overview_dto(card) for card in cards]


@router.post("", response_model=CarDTO, status_code=201)
async def create_car(
    payload: CarCreate,
    session: AsyncSession = Depends(get_session),
    _: int = Depends(require_perm("cars")),
) -> CarDTO:
    plate = payload.plate.strip().upper()  # нормализация номера — как в боте
    if await cars_service.plate_exists(session, plate):
        raise Conflict(f"номер {plate} уже занят")
    car = await cars_service.create_car(
        session,
        plate=plate,
        model=payload.model,
        photo_file_id=payload.photo_file_id,
        photo_path=payload.photo_path,
    )
    return _car_dto(car, None)


@router.patch("/{car_id}", response_model=CarDTO)
async def update_car(
    car_id: int,
    payload: CarUpdate,
    session: AsyncSession = Depends(get_session),
    _: int = Depends(require_perm("cars")),
) -> CarDTO:
    """Правка номера и марки. Позицию, пробег и онлайн ведёт Traccar — их тут нет.

    Имя устройства в самом Traccar от этого не меняется: это его собственные данные.
    """
    car = await cars_service.get_car(session, car_id)
    if car is None:
        raise NotFound(f"машина {car_id} не найдена")
    car = await edits.update_car(session, car, payload.model_dump(exclude_unset=True))
    drivers = await drivers_service.active_by_car(session, [car.id])
    return _car_dto(car, drivers.get(car.id))


@router.put("/{car_id}/photo", response_model=CarDTO)
async def replace_photo(
    car_id: int,
    file: UploadFile,
    session: AsyncSession = Depends(get_session),
    _: int = Depends(require_perm("cars")),
) -> CarDTO:
    """Замена основного фото машины из веб-админки."""
    car = await cars_service.get_car(session, car_id)
    if car is None:
        raise NotFound(f"машина {car_id} не найдена")
    car.photo_file_id = await store_photo(file)
    car.photo_path = None  # файла на диске нет — как у фото, присланного боту
    await session.commit()
    await session.refresh(car)
    drivers = await drivers_service.active_by_car(session, [car.id])
    return _car_dto(car, drivers.get(car.id))


@router.get("/{car_id}", response_model=CarDTO)
async def get_car(
    car_id: int,
    session: AsyncSession = Depends(get_session),
    _: str = Depends(require_core),
) -> CarDTO:
    car = await cars_service.get_car(session, car_id)
    if car is None:
        raise NotFound(f"машина {car_id} не найдена")
    drivers = await drivers_service.active_by_car(session, [car.id])
    return _car_dto(car, drivers.get(car.id))


async def _history_counters(session: AsyncSession, car_id: int) -> dict[str, int]:
    """Что именно потеряется вместе с машиной."""
    counters: dict[str, int] = {}
    for label, model in (
        ("телеметрия", Telemetry),
        ("штрафы", Fine),
        ("ТО", MaintenanceItem),
        ("команды", Command),
    ):
        count = await session.scalar(
            select(func.count()).select_from(model).where(model.car_id == car_id)
        )
        if count:
            counters[label] = int(count)
    return counters


@router.delete("/{car_id}", status_code=204, response_model=None)
async def delete_car(
    car_id: int,
    session: AsyncSession = Depends(get_session),
    _: int = Depends(require_perm("cars")),
) -> None:
    car = await cars_service.get_car(session, car_id)
    if car is None:
        raise NotFound(f"машина {car_id} не найдена")
    if car.status is not CarStatus.free:
        raise Conflict(f"машина {car.plate} занята водителем")

    # На PostgreSQL FK стоят на CASCADE: удаление молча снесло бы телеметрию,
    # штрафы, ТО и аудит команд. Историю удаляем только осознанно, не мимоходом.
    history = await _history_counters(session, car_id)
    if history:
        parts = ", ".join(f"{name}: {count}" for name, count in history.items())
        raise Conflict(
            f"по машине {car.plate} есть история ({parts}) — удаление уничтожит её"
        )

    await cars_service.delete_car(session, car)
