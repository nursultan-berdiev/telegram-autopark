"""Роутер schedules: график платежей водителя (см. plan/03)."""
from __future__ import annotations

from datetime import date, datetime, timezone

from fastapi import APIRouter, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app import audit
from app.auth import require_core, require_perm
from app.db.models import PaymentSchedule, SchedulePeriod
from app.db.session import get_session
from app.domain import debts
from app.domain import drivers as drivers_service
from app.domain import schedules as sched
from app.errors import DomainError, NotFound
from app.routers._dto import schedule_change_dto, schedule_status_dto
from contracts import (
    DuePostpone,
    ScheduleChangeDTO,
    ScheduleDTO,
    ScheduleUpsert,
    ScheduleWithStatus,
)

router = APIRouter()


def _utc(dt: datetime | None) -> datetime | None:
    # SQLite в тестах отдаёт naive datetime — приводим к UTC для контракта.
    if dt is not None and dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


def _schedule_dto(schedule: PaymentSchedule) -> ScheduleDTO:
    return ScheduleDTO(
        id=schedule.id,
        driver_id=schedule.driver_id,
        period=schedule.period.value,
        interval_days=schedule.interval_days,
        amount=schedule.amount,
        paid_in_period=schedule.paid_in_period,
        next_due_date=_utc(schedule.next_due_date),
        active=schedule.active,
    )


def _with_status(schedule: PaymentSchedule) -> ScheduleWithStatus:
    # У остановленного графика долга нет: иначе вернувшийся водитель выглядит
    # должником за всё время, пока не работал.
    status = schedule_status_dto(sched.schedule_status(schedule), schedule) if schedule.active else None
    return ScheduleWithStatus(schedule=_schedule_dto(schedule), status=status)


@router.get("/drivers/{driver_id}/schedule", response_model=ScheduleWithStatus)
async def get_driver_schedule(
    driver_id: int,
    session: AsyncSession = Depends(get_session),
    _: str = Depends(require_core),
) -> ScheduleWithStatus:
    schedule = await sched.get_schedule(session, driver_id)
    if schedule is None:
        return ScheduleWithStatus(schedule=None, status=None)
    return _with_status(schedule)


@router.put("/drivers/{driver_id}/schedule", response_model=ScheduleWithStatus)
async def put_driver_schedule(
    driver_id: int,
    payload: ScheduleUpsert,
    session: AsyncSession = Depends(get_session),
    _: int = Depends(require_perm("payments")),
) -> ScheduleWithStatus:
    driver = await drivers_service.get_driver(session, driver_id)
    if driver is None:
        raise NotFound(f"водитель {driver_id} не найден")

    try:
        period = SchedulePeriod(payload.period)
    except ValueError:
        raise DomainError(f"неизвестная периодичность: {payload.period}", status_code=422)
    if period is SchedulePeriod.custom and not payload.interval_days:
        raise DomainError("для period=custom нужен interval_days", status_code=422)

    schedule = await sched.set_schedule(
        session,
        driver_id=driver_id,
        period=period,
        interval_days=payload.interval_days,
        amount=payload.amount,
        next_due_date=sched.due_moment(payload.next_due_date),
    )
    return _with_status(schedule)


async def _move_due(
    request: Request, session: AsyncSession, driver_id: int, due_on: date | None
) -> ScheduleChangeDTO:
    change = await debts.move_due(
        session, driver_id, due_on=due_on, now=datetime.now(timezone.utc)
    )
    audit.detail(
        request.scope,
        due_from=change.before.next_due_date.isoformat(),
        due_to=change.after.next_due_date.isoformat(),
        written_off=str(change.before.debt_now),
    )
    return schedule_change_dto(change, await sched.get_schedule(session, driver_id))


@router.post("/drivers/{driver_id}/schedule/postpone", response_model=ScheduleChangeDTO)
async def postpone_due(
    driver_id: int,
    payload: DuePostpone,
    request: Request,
    session: AsyncSession = Depends(get_session),
    _: int = Depends(require_perm("payments")),
) -> ScheduleChangeDTO:
    """«Отложить»: срок — на выбранный день, пропущенные дни не начисляются."""
    return await _move_due(request, session, driver_id, payload.due_on)


@router.post("/drivers/{driver_id}/schedule/clear-debt", response_model=ScheduleChangeDTO)
async def clear_debt(
    driver_id: int,
    request: Request,
    session: AsyncSession = Depends(get_session),
    _: int = Depends(require_perm("payments")),
) -> ScheduleChangeDTO:
    """«Долга нет»: списать наступившие сроки, следующий — ближайший по графику."""
    return await _move_due(request, session, driver_id, None)
