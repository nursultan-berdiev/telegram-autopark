"""DTO отчётов и напоминаний."""
from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from .common import DTO


class CarDriverRow(DTO):
    plate: str
    model: str | None = None
    status: str
    driver_name: str | None = None
    driver_phone: str | None = None


class UpcomingRow(DTO):
    driver_id: int
    driver_name: str
    plate: str | None = None
    next_due_date: datetime
    amount: Decimal
    debt_now: Decimal
    is_overdue: bool
    overdue_days: int = 0
    summary: str


class DriverTotalRow(DTO):
    """Строка на каждую машину водителя: оплаты за разные машины не складываются."""

    driver_id: int
    driver_name: str
    car_id: int | None = None
    car_plate: str | None = None
    is_current: bool = True  # ездит на ней сейчас
    payments_count: int
    total: Decimal


class CarTotalRow(DTO):
    car_id: int
    plate: str
    payments_count: int
    total: Decimal


class ReminderItem(DTO):
    schedule_id: int
    driver_id: int
    tg_user_id: int
    kind: str
    text: str


class ReminderPlanDTO(DTO):
    reminders: list[ReminderItem] = []
    owner_digest: list[str] = []
    today: date | None = None


class ReminderMark(DTO):
    schedule_ids: list[int]
    # По умолчанию дату ставит сервер: у клиента может быть другая таймзона,
    # и тогда антиспам «раз в день» молча перестаёт работать.
    on_date: date | None = None


class DriverNotice(DTO):
    """Одно сообщение водителю (предупреждение о сроке / блок включён)."""

    schedule_id: int
    tg_user_id: int
    text: str


class DriverNoticePlan(DTO):
    notices: list[DriverNotice] = []
    today: date | None = None


class AdminDigest(DTO):
    """Готовый текст сводки владельцу (кто оплатил/нет, автоблокировки)."""

    text: str | None = None
    today: date | None = None


class OutboundMessageDTO(DTO):
    """Исходящее сообщение из очереди: бот шлёт получателю и помечает отправленным."""

    id: int
    recipient_tg_user_id: int
    kind: str
    text: str


class AssistantTurn(DTO):
    """Одна реплика текущего разговора с ассистентом (владелец или ассистент)."""

    role: Literal["user", "assistant"]
    text: str


class AssistantQuery(DTO):
    question: str
    # История текущего разговора (старые реплики → новые), без самого question.
    # Пустая — начало разговора. Разговор живёт только в рамках сессии «Спросить ИИ».
    history: list[AssistantTurn] = []


class AssistantAnswer(DTO):
    answer: str


class TodayPaymentRow(DTO):
    """Дашборд «Оплаты на сегодня»: кто должен заплатить сегодня и заплатил ли."""

    driver_id: int
    driver_name: str
    car_id: int | None = None
    car_plate: str | None = None
    due_at: datetime | None = None  # срок по графику; None — графика нет
    amount_due: Decimal | None = None  # сумма за период
    paid_today: Decimal = Decimal(0)
    debt_now: Decimal = Decimal(0)
    overdue_days: int = 0
    status: str  # paid — оплатил, partial — внёс, но долг остался, unpaid — не платил
