"""Роутер drivers: список, карточка, регистрация по инвайту, увольнение."""
from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal

from fastapi import APIRouter, Depends, UploadFile
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import require_core, require_perm
from app.db.models import Driver
from app.db.session import get_session
from app.domain import cars as cars_service
from app.domain import driver_overview
from app.domain import drivers as drivers_service
from app.domain import edits
from app.domain import schedules as schedules_service
from app.domain import invitations as invitations_service
from app.errors import Conflict, NotFound
from app.routers._dto import DRIVER_PROFILE_FIELDS, file_rev
from app.routers.media import store_photo
from contracts import (
    DriverCarTotalDTO,
    DriverDTO,
    DriverOverviewDTO,
    DriverRegister,
    DriverStatsDTO,
    DriverUpdate,
    DriverWithStats,
)

router = APIRouter()


class FireResult(BaseModel):
    """Локальная модель ответа увольнения — такого DTO в contracts нет."""

    freed_plate: str | None = None


def _utc(dt: datetime | None) -> datetime | None:
    # SQLite в тестах отдаёт naive datetime — приводим к UTC для контракта.
    if dt is not None and dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


def _driver_dto(driver: Driver, car_plate: str | None = None) -> DriverDTO:
    return DriverDTO(
        id=driver.id,
        tg_user_id=driver.tg_user_id,
        full_name=driver.full_name,
        phone=driver.phone,
        inn=driver.inn,
        selfie_file_id=driver.selfie_file_id,
        selfie_path=driver.selfie_path,
        car_id=driver.car_id,
        car_plate=car_plate,
        active=driver.active,
        fired_at=_utc(driver.fired_at),
        created_at=_utc(driver.created_at),
        selfie_rev=file_rev(driver.selfie_file_id),
        **{key: getattr(driver, key) for key in DRIVER_PROFILE_FIELDS},
    )


@router.get("", response_model=list[DriverDTO])
async def list_drivers(
    active: bool = True,
    session: AsyncSession = Depends(get_session),
    _: str = Depends(require_core),
) -> list[DriverDTO]:
    drivers = await drivers_service.list_drivers(session, active=active)
    # list_drivers грузит Driver.car через selectinload — car доступен синхронно.
    return [_driver_dto(d, d.car.plate if d.car else None) for d in drivers]


def _overview_dto(card: driver_overview.DriverCard) -> DriverOverviewDTO:
    """Карточка домена → DTO; время приводим к UTC, как во всех ответах API."""
    d, paid, schedule, status = card.driver, card.last_payment, card.schedule, card.status
    return DriverOverviewDTO(
        id=d.id,
        full_name=d.full_name,
        phone=d.phone,
        has_selfie=bool(d.selfie_file_id),
        selfie_rev=file_rev(d.selfie_file_id),
        active=d.active,
        hired_at=_utc(d.created_at),
        fired_at=_utc(d.fired_at),
        car_id=d.car_id,
        car_plate=d.car.plate if d.car else None,
        car_model=d.car.model if d.car else None,
        payments_count=card.payments_count,
        total_paid=card.total_paid,
        last_payment_at=_utc(paid.paid_at or paid.created_at) if paid else None,
        last_payment_amount=paid.amount if paid else None,
        schedule_amount=schedule.amount if schedule else None,
        schedule_period=(
            schedules_service.period_label(schedule.period, schedule.interval_days)
            if schedule else None
        ),
        next_payment_due=_utc(status.next_due_date) if status else None,
        payment_overdue_days=status.overdue_days if status else 0,
        payment_debt=status.debt_now if status else Decimal(0),
        last_inspection_at=_utc(card.last_inspection_at),
        inspection_due_on=card.photo.next_due_on if card.photo else None,
        inspection_overdue_days=card.photo.overdue_days if card.photo else 0,
        inspection_days_left=card.inspection_days_left,
        unpaid_fines=card.unpaid_fines,
    )


# Регистрируется выше /{driver_id}: иначе «overview» попал бы в driver_id и дал 422.
@router.get("/overview", response_model=list[DriverOverviewDTO])
async def overview(
    active: bool = True,
    session: AsyncSession = Depends(get_session),
    _: str = Depends(require_core),
) -> list[DriverOverviewDTO]:
    """Раздел «Водители»: по карточке на водителя одним запросом."""
    cards = await driver_overview.cards(session, datetime.now(timezone.utc), active=active)
    return [_overview_dto(card) for card in cards]


@router.get("/{driver_id}", response_model=DriverWithStats)
async def get_driver(
    driver_id: int,
    session: AsyncSession = Depends(get_session),
    _: str = Depends(require_core),
) -> DriverWithStats:
    driver = await drivers_service.get_driver(session, driver_id)
    if driver is None:
        raise NotFound(f"водитель {driver_id} не найден")
    stats = await drivers_service.driver_stats(session, driver_id)
    return DriverWithStats(
        driver=_driver_dto(driver, driver.car.plate if driver.car else None),
        stats=DriverStatsDTO(
            payments_count=stats.payments_count,
            total_paid=Decimal(str(stats.total_paid)),
            by_car=[
                DriverCarTotalDTO(
                    car_id=row.car_id, car_plate=row.plate, is_current=row.is_current,
                    payments_count=row.count, total=row.total,
                )
                for row in stats.by_car
            ],
        ),
    )


@router.post("/register", response_model=DriverDTO)
async def register(
    payload: DriverRegister,
    session: AsyncSession = Depends(get_session),
    _: str = Depends(require_core),
) -> DriverDTO:
    check = await invitations_service.resolve_invitation(session, payload.code)
    if not check.ok:
        raise Conflict(check.problem.value)

    driver = await drivers_service.register_driver(
        session,
        tg_user_id=payload.tg_user_id,
        full_name=payload.full_name,
        phone=payload.phone,
        inn=payload.inn or "",
        selfie_file_id=payload.selfie_file_id,
        selfie_path=payload.selfie_path,
        car_id=check.invitation.car_id,
        commit=False,
    )
    await invitations_service.mark_used(
        session, check.invitation, used_by=payload.tg_user_id, commit=False
    )
    # Регистрация и гашение инвайта — одна транзакция: иначе бывает водитель
    # без погашенного инвайта или наоборот.
    await session.commit()
    await session.refresh(driver)

    car = await cars_service.get_car(session, driver.car_id)
    return _driver_dto(driver, car.plate if car else None)


@router.patch("/{driver_id}", response_model=DriverDTO)
async def update_driver(
    driver_id: int,
    payload: DriverUpdate,
    session: AsyncSession = Depends(get_session),
    _: int = Depends(require_perm("drivers")),
) -> DriverDTO:
    """Правка ФИО, телефона и ИНН. Telegram-аккаунт — личность водителя, его не меняем."""
    driver = await drivers_service.get_driver(session, driver_id)
    if driver is None:
        raise NotFound(f"водитель {driver_id} не найден")
    driver = await edits.update_driver(session, driver, payload.model_dump(exclude_unset=True))
    car = await cars_service.get_car(session, driver.car_id) if driver.car_id else None
    return _driver_dto(driver, car.plate if car else None)


@router.put("/{driver_id}/selfie", response_model=DriverDTO)
async def replace_selfie(
    driver_id: int,
    file: UploadFile,
    session: AsyncSession = Depends(get_session),
    _: int = Depends(require_perm("drivers")),
) -> DriverDTO:
    """Замена фото водителя из веб-админки (при регистрации его присылают боту)."""
    driver = await drivers_service.get_driver(session, driver_id)
    if driver is None:
        raise NotFound(f"водитель {driver_id} не найден")
    driver.selfie_file_id = await store_photo(file)
    driver.selfie_path = None
    await session.commit()
    await session.refresh(driver)
    car = await cars_service.get_car(session, driver.car_id) if driver.car_id else None
    return _driver_dto(driver, car.plate if car else None)


@router.post("/{driver_id}/fire", response_model=FireResult)
async def fire(
    driver_id: int,
    session: AsyncSession = Depends(get_session),
    _: int = Depends(require_perm("drivers")),
) -> FireResult:
    driver = await drivers_service.get_driver(session, driver_id)
    if driver is None:
        raise NotFound(f"водитель {driver_id} не найден")
    plate = await drivers_service.fire_driver(session, driver)
    return FireResult(freed_plate=plate)
