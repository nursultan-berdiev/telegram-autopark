"""DTO платежей и распознавания чеков."""
from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from .common import DTO
from .schedules import ScheduleStatusDTO


class PaymentDTO(DTO):
    id: int
    driver_id: int
    car_id: int | None = None
    amount: Decimal
    paid_at: datetime | None = None
    receipt_file_id: str | None = None
    receipt_path: str | None = None
    receipt_kind: str = "photo"
    status: str = "confirmed"
    created_at: datetime | None = None
    # Правка суммы админом: как было записано и ждёт ли правка «Пересчитать».
    original_amount: Decimal | None = None
    needs_recalc: bool = False
    edited_at: datetime | None = None
    edited_by: int | None = None
    # Зачем правили; на график не влияет.
    note: str | None = None
    created_by: int | None = None  # кто записал наличные; у чека из бота пусто


class CarPaymentDTO(PaymentDTO):
    """Оплата в истории машины: платить мог любой водитель, поэтому с именем."""

    driver_name: str | None = None


class RecognizedReceiptDTO(DTO):
    # Нечитаемый чек и чек без суммы — разные случаи: первый просят переснять.
    readable: bool = True
    amount: Decimal | None = None
    currency: str | None = None
    paid_at: datetime | None = None
    note: str | None = None
    raw_text: str | None = None


class PaymentCreate(DTO):
    driver_id: int
    amount: Decimal
    paid_at: datetime | None = None
    receipt_file_id: str | None = None
    receipt_path: str | None = None
    receipt_kind: str = "photo"
    receipt_hash: str | None = None
    recognized: RecognizedReceiptDTO | None = None


class PaymentResult(DTO):
    """Итог платежа: сам платёж плюс что стало с графиком."""

    payment: PaymentDTO
    periods_closed: int = 0
    paid_in_period: Decimal = Decimal("0.00")
    remaining_current: Decimal = Decimal("0.00")
    next_due_date: datetime | None = None
    duplicate: bool = False


class PaymentAdminDTO(PaymentDTO):
    """Оплата для раздела «Оплаты»: с водителем, машиной и тем, что распознал ИИ."""

    driver_name: str | None = None
    car_plate: str | None = None
    recognized_amount: Decimal | None = None
    recognized_paid_at: datetime | None = None
    recognized_note: str | None = None
    # Учтена ли оплата в текущем графике (внесена после последней установки
    # условий). Нет — её правка график не меняет.
    in_current_schedule: bool | None = None


class PaymentUpdate(DTO):
    """Правка оплаты: передаются только изменённые поля. График — через «Пересчитать»."""

    amount: Decimal | None = None
    paid_at: datetime | None = None
    note: str | None = None


class RecalcResultDTO(DTO):
    """Итог «Пересчитать»: что стало с графиком и с блокировкой двигателя."""

    applied: int = 0
    outside: int = 0
    delta: Decimal = Decimal("0.00")
    before: ScheduleStatusDTO | None = None
    after: ScheduleStatusDTO | None = None
    engine: str
    engine_text: str


class CashPaymentCreate(DTO):
    """Наличные, записанные в админке: чека нет, машина — текущая водителя."""

    amount: Decimal
    paid_at: datetime | None = None  # пусто — сейчас
    note: str | None = None


class ScheduleChangeDTO(DTO):
    """Что стало с графиком и двигателем после переноса срока или наличных."""

    before: ScheduleStatusDTO | None = None
    after: ScheduleStatusDTO | None = None
    engine: str
    engine_text: str
    payment: PaymentDTO | None = None
