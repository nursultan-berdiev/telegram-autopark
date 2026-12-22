"""Операции с платежами и защита от повторной отправки чека."""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, replace
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from zoneinfo import ZoneInfo

from sqlalchemy import ColumnElement, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Car, Driver, Payment, PaymentStatus
from app.clients.ai_gateway import RecognizedReceipt


def receipt_hash(image_bytes: bytes) -> str:
    return hashlib.sha256(image_bytes).hexdigest()


async def is_duplicate(session: AsyncSession, rhash: str) -> bool:
    """Проверяет, был ли уже принят чек с таким содержимым (любой водитель)."""
    existing = await session.scalar(
        select(Payment.id).where(Payment.receipt_hash == rhash)
    )
    return existing is not None


async def create_payment(
    session: AsyncSession,
    *,
    driver_id: int,
    car_id: int | None,
    amount: float,
    paid_at: datetime | None,
    receipt_file_id: str | None,
    receipt_path: str | None,
    receipt_hash: str,
    recognized: RecognizedReceipt,
    receipt_kind: str = "photo",
    commit: bool = True,
) -> Payment:
    payment = Payment(
        driver_id=driver_id,
        car_id=car_id,
        amount=amount,
        paid_at=paid_at,
        receipt_file_id=receipt_file_id,
        receipt_path=receipt_path,
        receipt_hash=receipt_hash,
        receipt_kind=receipt_kind,
        recognized_data=json.dumps(
            {
                "readable": recognized.readable,
                "amount": recognized.amount,
                "currency": recognized.currency,
                "paid_at": recognized.paid_at_raw,
                "note": recognized.note,
            },
            ensure_ascii=False,
        ),
        status=PaymentStatus.confirmed,
    )
    session.add(payment)
    # commit=False — когда вызывающий кладёт платёж и график одной транзакцией.
    if commit:
        await session.commit()
    else:
        await session.flush()
    await session.refresh(payment)
    return payment


async def list_payments_by_driver(
    session: AsyncSession, driver_id: int
) -> list[Payment]:
    result = await session.scalars(
        select(Payment)
        .where(Payment.driver_id == driver_id)
        .order_by(Payment.created_at.desc())
    )
    return list(result.all())


def _paid_moment() -> ColumnElement[datetime]:
    """Когда оплатили: дата из чека, а без неё — время приёма чека ботом."""
    return func.coalesce(Payment.paid_at, Payment.created_at)


async def list_payments_by_car(
    session: AsyncSession, car_id: int, *, limit: int = 50
) -> list[tuple[Payment, str | None]]:
    """Оплаты по машине от любого водителя, свежие первыми: (платёж, имя водителя)."""
    rows = await session.execute(
        select(Payment, Driver.full_name)
        .join(Driver, Driver.id == Payment.driver_id, isouter=True)
        .where(Payment.car_id == car_id)
        .order_by(_paid_moment().desc(), Payment.id.desc())
        .limit(limit)
    )
    return [(payment, name) for payment, name in rows.all()]


async def last_by_car(session: AsyncSession) -> dict[int, Payment]:
    """Последняя оплата каждой машины — одним запросом на весь парк."""
    ranked = (
        select(
            Payment.id,
            func.row_number()
            .over(partition_by=Payment.car_id, order_by=(_paid_moment().desc(), Payment.id.desc()))
            .label("rn"),
        )
        .where(Payment.car_id.is_not(None))
        .subquery()
    )
    rows = await session.scalars(
        select(Payment).join(ranked, ranked.c.id == Payment.id).where(ranked.c.rn == 1)
    )
    return {payment.car_id: payment for payment in rows}


@dataclass(frozen=True)
class CarPaid:
    """Сколько водитель заплатил за одну машину."""

    car_id: int | None  # None — машину удалили
    plate: str | None
    is_current: bool
    count: int
    total: Decimal


async def paid_by_car(
    session: AsyncSession, driver_id: int | None = None
) -> dict[int, list[CarPaid]]:
    """Оплаты каждого водителя по машинам: текущая первой (и без оплат), дальше свежие.

    У водителя без машины и без оплат список пустой.
    """
    paid_query = (
        select(
            Payment.driver_id, Payment.car_id, Car.plate,
            func.count(Payment.id), func.sum(Payment.amount),
        )
        .join(Car, Car.id == Payment.car_id, isouter=True)
        .group_by(Payment.driver_id, Payment.car_id, Car.plate)
        .order_by(func.max(Payment.id).desc())
    )
    current_query = select(Driver.id, Car.id, Car.plate).join(Car, Car.id == Driver.car_id)
    if driver_id is not None:
        paid_query = paid_query.where(Payment.driver_id == driver_id)
        current_query = current_query.where(Driver.id == driver_id)
    current = {did: (car_id, plate) for did, car_id, plate in await session.execute(current_query)}

    result: dict[int, list[CarPaid]] = {
        did: [CarPaid(car_id, plate, True, 0, Decimal(0))] for did, (car_id, plate) in current.items()
    }
    for did, car_id, plate, count, total in await session.execute(paid_query):
        rows = result.setdefault(did, [])
        row = CarPaid(car_id, plate, False, count, Decimal(total or 0))
        if did in current and current[did][0] == car_id:
            rows[0] = replace(row, is_current=True)
        else:
            rows.append(row)
    return result


async def last_by_driver(session: AsyncSession) -> dict[int, Payment]:
    """Последняя оплата каждого водителя; у водителя с машиной — за эту машину."""
    ranked = (
        select(
            Payment.id,
            func.row_number()
            .over(
                partition_by=Payment.driver_id,
                order_by=(_paid_moment().desc(), Payment.id.desc()),
            )
            .label("rn"),
        )
        .join(Driver, Driver.id == Payment.driver_id)
        .where(or_(Driver.car_id.is_(None), Payment.car_id == Driver.car_id))
        .subquery()
    )
    rows = await session.scalars(
        select(Payment).join(ranked, ranked.c.id == Payment.id).where(ranked.c.rn == 1)
    )
    return {payment.driver_id: payment for payment in rows}


async def totals_by_driver(session: AsyncSession) -> dict[int, tuple[int, Decimal]]:
    """Сколько раз и сколько всего заплатил каждый водитель."""
    rows = await session.execute(
        select(Payment.driver_id, func.count(Payment.id), func.sum(Payment.amount))
        .group_by(Payment.driver_id)
    )
    return {driver_id: (count, Decimal(total or 0)) for driver_id, count, total in rows.all()}


async def list_recent(
    session: AsyncSession, *, hours: int = 24, limit: int = 50
) -> list[tuple[Payment, str | None, str | None]]:
    """Последние оплаты по всему парку: (платёж, номер машины, имя водителя).

    Для ИИ-ассистента («кто оплатил сегодня/за сутки»): по парку, с лимитом —
    в домене до этого был только помощник по одному водителю. `hours` ограничиваем
    (вход может прийти от LLM): иначе отрицательное/огромное значение даёт пустую
    выдачу или OverflowError в timedelta.
    """
    try:
        hours = max(1, min(int(hours), 720))
    except (TypeError, ValueError):
        hours = 24
    since = datetime.now(timezone.utc) - timedelta(hours=hours)
    rows = await session.execute(
        select(Payment, Car.plate, Driver.full_name)
        .join(Car, Car.id == Payment.car_id, isouter=True)
        .join(Driver, Driver.id == Payment.driver_id, isouter=True)
        .where(Payment.created_at >= since)
        .order_by(Payment.created_at.desc())
        .limit(limit)
    )
    return [(payment, plate, name) for payment, plate, name in rows.all()]


async def paid_today(
    session: AsyncSession, tz: str, *, now: datetime | None = None
) -> list[tuple[int, str | None, str | None, float]]:
    """Оплаты за текущие локальные сутки, свёрнутые по водителю.

    Возвращает (driver_id, имя, номер машины, сумма за день). Граница суток —
    по часовому поясу парка (в отличие от `list_recent`, который считает окно
    часов от now в UTC): для сводки «кто оплатил сегодня» нужен именно день.
    `now` передаётся из сводки, чтобы все её части считались от одного момента;
    по умолчанию — текущее время.
    """
    if now is None:
        now = datetime.now(timezone.utc)
    now_local = now.astimezone(ZoneInfo(tz))
    midnight_local = now_local.replace(hour=0, minute=0, second=0, microsecond=0)
    since = midnight_local.astimezone(timezone.utc)
    rows = await session.execute(
        select(
            Driver.id,
            Driver.full_name,
            Car.plate,
            func.coalesce(func.sum(Payment.amount), 0),
        )
        .join(Driver, Driver.id == Payment.driver_id)
        .join(Car, Car.id == Payment.car_id, isouter=True)
        .where(
            Payment.created_at >= since,
            Payment.status == PaymentStatus.confirmed,
        )
        .group_by(Driver.id, Driver.full_name, Car.plate)
        .order_by(Driver.full_name)
    )
    return [(did, name, plate, float(total)) for did, name, plate, total in rows.all()]
