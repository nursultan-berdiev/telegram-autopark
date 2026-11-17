"""Правка записей из админки: машина, водитель, штраф.

Правим только то, чем владеем сами. Что приходит из внешних источников,
здесь не меняется: у штрафа из tolom.kg/carcheck сумму, скидку, статью,
место, дату и номер постановления перезапишет плановая проверка (а номер ещё
и ключ от дублей), у машины позицию, пробег и связь из Traccar ведёт адаптер.
"""
from __future__ import annotations

from datetime import date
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
    "payment_code", "delivery_date", "discount_until", "protocol_kind", "currency",
)
# Как выявлен штраф — те же значения, что даёт импорт из tolom.kg.
PROTOCOL_KINDS = ("bg", "erpn")


# Значения списков на фронте (lib/fields.ts) — менять вместе.
FUEL_TYPES = ("petrol", "gas_propane", "gas_methane", "petrol_gas", "diesel", "hybrid", "electric")
TRANSMISSIONS = ("automatic", "manual", "robot", "cvt")


def _text(raw: str | None) -> str | None:
    return (raw or "").strip() or None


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
    if "year" in fields:
        year = fields["year"]
        if year is not None and not (1950 <= year <= date.today().year + 1):
            raise DomainError(f"год выпуска {year} не похож на настоящий", status_code=422)
        car.year = year
    if "vin" in fields:
        # VIN пишут с пробелами и строчными — храним как в техпаспорте.
        car.vin = "".join((fields["vin"] or "").split()).upper() or None
    if "sts_number" in fields:
        car.sts_number = "".join((fields["sts_number"] or "").split()).upper() or None
    for key, allowed in (("fuel_type", FUEL_TYPES), ("transmission", TRANSMISSIONS)):
        if key in fields:
            value = (fields[key] or "").strip() or None
            if value is not None and value not in allowed:
                raise DomainError(f"неизвестное значение {key}: {value}", status_code=422)
            setattr(car, key, value)
    for key in ("color", "registered_owner", "note"):
        if key in fields:
            setattr(car, key, _text(fields[key]))
    if "osago_until" in fields:
        car.osago_until = fields["osago_until"]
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
    if "birth_date" in fields:
        born = fields["birth_date"]
        if born is not None and not (date(1930, 1, 1) <= born <= date.today()):
            raise DomainError("дата рождения не похожа на настоящую", status_code=422)
        driver.birth_date = born
    for key in ("passport_number", "license_number"):
        if key in fields:
            setattr(driver, key, "".join((fields[key] or "").split()).upper() or None)
    if "license_categories" in fields:
        cats = (fields["license_categories"] or "").replace(",", " ").upper().split()
        driver.license_categories = ", ".join(cats) or None
    for key in ("address", "emergency_contact", "passport_issued_by", "note"):
        if key in fields:
            setattr(driver, key, _text(fields[key]))
    for key in ("passport_issued_on", "passport_expires_on", "license_issued_on", "license_expires_on"):
        if key in fields:
            setattr(driver, key, fields[key])
    for issued, expires, what in (
        ("passport_issued_on", "passport_expires_on", "паспорта"),
        ("license_issued_on", "license_expires_on", "удостоверения"),
    ):
        start, end = getattr(driver, issued), getattr(driver, expires)
        if start and end and end < start:
            raise DomainError(f"срок {what} кончается раньше даты выдачи", status_code=422)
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
    if "payment_code" in fields:
        fine.payment_code = (fields["payment_code"] or "").strip()[:32] or None
    if "currency" in fields:
        fine.currency = (fields["currency"] or "").strip().upper()[:8] or None
    for key in ("delivery_date", "discount_until"):
        if key in fields:
            setattr(fine, key, fields[key])
    if "protocol_kind" in fields:
        kind = (fields["protocol_kind"] or "").strip().lower() or None
        if kind is not None and kind not in PROTOCOL_KINDS:
            raise DomainError("как выявлено: bg или erpn", status_code=422)
        fine.protocol_kind = kind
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

