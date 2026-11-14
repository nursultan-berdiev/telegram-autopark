"""Раздел «Водители»: карточка на каждого водителя для списка в админке.

Только чтение. Как и обзор машин, каждый блок — один запрос на всех водителей,
а не по запросу на карточку.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Driver, Fine, FineStatus, Payment, PaymentSchedule
from app.domain import drivers as drivers_domain
from app.domain import payments as payments_domain
from app.domain import photo_inspections as photo_domain
from app.domain import schedules as schedules_domain


@dataclass
class DriverCard:
    """Всё о водителе для его карточки; None — данных нет."""

    driver: Driver
    payments_count: int
    total_paid: Decimal
    last_payment: Payment | None
    schedule: PaymentSchedule | None
    status: schedules_domain.ScheduleStatus | None  # состояние графика на сейчас
    last_inspection_at: datetime | None
    photo: photo_domain.PhotoStatus | None  # срок фотоконтроля (только у водителя с машиной)
    inspection_days_left: int | None  # до срока по календарю парка
    unpaid_fines: int


async def cards(session: AsyncSession, now: datetime, *, active: bool) -> list[DriverCard]:
    """Карточки работающих (active=True) или уволенных водителей."""
    drivers = await drivers_domain.list_drivers(session, active=active)
    ids = [d.id for d in drivers]
    schedules = {
        s.driver_id: s
        for s in await session.scalars(
            select(PaymentSchedule).where(
                PaymentSchedule.driver_id.in_(ids), PaymentSchedule.active.is_(True)
            )
        )
    }
    photo = {s.driver_id: s for s in await photo_domain.statuses(session, now)}
    last_payments = await payments_domain.last_by_driver(session)
    totals = await payments_domain.totals_by_driver(session)
    last_inspections = await photo_domain.last_by_driver(session)
    fines = dict(
        (
            await session.execute(
                select(Fine.driver_id, func.count())
                .where(Fine.driver_id.in_(ids), Fine.status == FineStatus.unpaid)
                .group_by(Fine.driver_id)
            )
        ).all()
    )
    today = photo_domain.local_today(now)

    result: list[DriverCard] = []
    for d in drivers:
        schedule = schedules.get(d.id)
        status = photo.get(d.id)
        count, total = totals.get(d.id, (0, Decimal(0)))
        result.append(
            DriverCard(
                driver=d,
                payments_count=count,
                total_paid=total,
                last_payment=last_payments.get(d.id),
                schedule=schedule,
                status=schedules_domain.schedule_status(schedule, now) if schedule else None,
                last_inspection_at=last_inspections.get(d.id),
                photo=status,
                inspection_days_left=(status.next_due_on - today).days if status else None,
                unpaid_fines=fines.get(d.id, 0),
            )
        )
    return result
