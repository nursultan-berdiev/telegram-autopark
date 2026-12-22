"""Мелкие общие хелперы сборки DTO из ORM в роутерах."""
from __future__ import annotations

import hashlib
from datetime import datetime, timezone

from app.db.models import PaymentSchedule
from app.domain import debts
from app.domain import schedules as sched
from contracts import PaymentDTO, ScheduleChangeDTO, ScheduleStatusDTO


def utc(dt: datetime | None) -> datetime | None:
    """SQLite в тестах отдаёт naive datetime — приводим к UTC для контракта."""
    if dt is not None and dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


def schedule_status_dto(st: sched.ScheduleStatus, schedule: PaymentSchedule) -> ScheduleStatusDTO:
    """Состояние графика: расчёт — в домене, здесь только подписи."""
    return ScheduleStatusDTO(
        next_due_date=st.next_due_date,
        amount=st.amount,
        paid_in_period=st.paid_in_period,
        remaining_current=st.remaining_current,
        overdue_periods=st.overdue_periods,
        overdue_days=st.overdue_days,
        debt_now=st.debt_now,
        is_overdue=st.is_overdue,
        summary=sched.due_summary(st),
        period_label=sched.period_label(schedule.period, schedule.interval_days),
        debt_dates=st.debt_dates,
        clear_due_date=st.clear_due_date,
    )


def schedule_change_dto(
    change: debts.ScheduleChange, schedule: PaymentSchedule | None, payment: PaymentDTO | None = None
) -> ScheduleChangeDTO:
    return ScheduleChangeDTO(
        before=schedule_status_dto(change.before, schedule) if change.before else None,
        after=schedule_status_dto(change.after, schedule) if change.after else None,
        engine=change.engine,
        engine_text=change.engine_text,
        payment=payment,
    )


def file_rev(file_id: str | None) -> str | None:
    """Короткая метка файла для адреса картинки: после замены фото адрес другой
    и браузер не покажет старое из кэша (медиа отдаётся с max-age)."""
    if not file_id:
        return None
    return hashlib.sha1(file_id.encode()).hexdigest()[:10]


# Анкета водителя (0031): одинаково уходит в DriverDTO из всех роутеров.
DRIVER_PROFILE_FIELDS = (
    "birth_date", "address", "emergency_contact",
    "passport_number", "passport_issued_by", "passport_issued_on", "passport_expires_on",
    "license_number", "license_categories", "license_issued_on", "license_expires_on",
    "note",
)
