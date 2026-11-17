"""Правка записей из админки: машина, водитель, штраф.

Правим только то, чем владеем сами. Что приходит из внешних источников,
здесь не меняется: у штрафа из tolom.kg/carcheck сумму, скидку, статью,
место, дату и номер постановления перезапишет плановая проверка (а номер ещё
и ключ от дублей), у машины позицию, пробег и связь из Traccar ведёт адаптер.
"""
from __future__ import annotations

from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Car, Driver, Fine
from app.errors import Conflict, DomainError

# Штрафы из этих источников — поля сервиса не правим.
SYNCED_FINE_SOURCES = ("tolom", "carcheck")
SYNCED_FINE_LOCKED = (
    "amount", "amount_to_pay", "issued_at", "external_ref",
    "article", "violation_title", "place",
)


def normalize_plate(raw: str) -> str:
    # Как при добавлении машины (POST /cars) и в боте: обрезать края, заглавные.
    return raw.strip().upper()


async def update_car(session: AsyncSession, car: Car, fields: dict) -> Car:
    if "plate" in fields:
        plate = normalize_plate(fields["plate"] or "")
        if not plate:
            raise DomainError("номер не может быть пустым", status_code=422)
        taken = await session.scalar(select(Car.id).where(Car.plate == plate, Car.id != car.id))
        if taken is not None:
            raise Conflict(f"номер {plate} уже занят другой машиной")
        car.plate = plate
    if "model" in fields:
        car.model = (fields["model"] or "").strip() or None
    await session.commit()
    await session.refresh(car)
    return car


async def update_driver(session: AsyncSession, driver: Driver, fields: dict) -> Driver:
    if "full_name" in fields:
        name = " ".join((fields["full_name"] or "").split())
        if not name:
            raise DomainError("ФИО не может быть пустым", status_code=422)
        driver.full_name = name[:256]
    if "phone" in fields:
        phone = (fields["phone"] or "").strip()
        if not phone:
            raise DomainError("телефон не может быть пустым", status_code=422)
        driver.phone = phone[:32]
    if "inn" in fields:
        driver.inn = (fields["inn"] or "").strip()[:32]
    await session.commit()
    await session.refresh(driver)
    return driver


async def update_fine(session: AsyncSession, fine: Fine, fields: dict) -> Fine:
    synced = fine.source in SYNCED_FINE_SOURCES
    locked = [f for f in SYNCED_FINE_LOCKED if f in fields] if synced else []
    if locked:
        raise DomainError(
            "у штрафа из tolom.kg эти поля ведёт сервис и перезапишет при проверке: " + ", ".join(locked),
            status_code=422,
        )
    if "driver_id" in fields:
        driver_id = fields["driver_id"]
        if driver_id is not None and await session.get(Driver, driver_id) is None:
            raise DomainError("такого водителя нет", status_code=422)
        fine.driver_id = driver_id
    if "note" in fields:
        fine.note = (fields["note"] or "").strip() or None
    for key in ("amount", "amount_to_pay"):
        if key in fields:
            value = fields[key]
            if value is not None and Decimal(value) < 0:
                raise DomainError("сумма не может быть отрицательной", status_code=422)
            setattr(fine, key, value)
    if "issued_at" in fields:
        if fields["issued_at"] is None:
            raise DomainError("дата нарушения обязательна", status_code=422)
        fine.issued_at = fields["issued_at"]
    for key in ("article", "violation_title", "place"):
        if key in fields:
            setattr(fine, key, (fields[key] or "").strip() or None)
    if "external_ref" in fields:
        ref = (fields["external_ref"] or "").strip() or None
        if ref is not None:
            dup = await session.scalar(
                select(func.count()).select_from(Fine).where(
                    Fine.car_id == fine.car_id, Fine.external_ref == ref, Fine.id != fine.id
                )
            )
            if dup:
                raise Conflict(f"у этой машины уже есть штраф с номером {ref}")
        fine.external_ref = ref
    await session.commit()
    await session.refresh(fine)
    return fine

