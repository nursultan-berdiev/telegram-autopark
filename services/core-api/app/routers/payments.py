"""Роутер payments: приём чеков, распознавание ИИ, применение к графику (см. plan/03)."""
from __future__ import annotations

import json
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, File, Query, Request, UploadFile
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app import audit
from app.auth import require_core, require_perm
from app.clients import ai_gateway
from app.clients.ai_gateway import RecognizedReceipt
from app.db.models import Car, Driver, Payment, PaymentSchedule
from app.db.session import get_session
from app.domain import cars as cars_service
from app.domain import debts
from app.domain import drivers as drivers_service
from app.domain import payment_edits
from app.domain import payments as pay
from app.domain import schedules as sched
from app.domain.timeutil import aware_utc, park_wall_time
from app.errors import Conflict, DomainError, NotFound
from app.routers._dto import schedule_change_dto, schedule_status_dto
from app.storage import media_type_for
from contracts import (
    CarPaymentDTO,
    CashPaymentCreate,
    PaymentAdminDTO,
    PaymentCreate,
    PaymentDTO,
    PaymentResult,
    PaymentUpdate,
    RecalcResultDTO,
    RecognizedReceiptDTO,
    ScheduleChangeDTO,
)

router = APIRouter()


def _utc(dt: datetime | None) -> datetime | None:
    # SQLite в тестах отдаёт naive datetime — приводим к UTC для контракта.
    if dt is not None and dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


def _payment_fields(payment: Payment) -> dict[str, object]:
    """Поля PaymentDTO из модели — одно место для PaymentDTO и CarPaymentDTO."""
    return {
        "id": payment.id,
        "driver_id": payment.driver_id,
        "car_id": payment.car_id,
        "amount": payment.amount,
        "paid_at": _utc(payment.paid_at),
        "receipt_file_id": payment.receipt_file_id,
        "receipt_path": payment.receipt_path,
        "receipt_kind": payment.receipt_kind,
        "status": payment.status.value,
        "created_at": _utc(payment.created_at),
        "original_amount": payment.original_amount,
        "needs_recalc": payment.applied_amount is not None,
        "edited_at": _utc(payment.edited_at),
        "edited_by": payment.edited_by,
        "note": payment.note,
        "created_by": payment.created_by,
    }


def _payment_dto(payment: Payment) -> PaymentDTO:
    return PaymentDTO(**_payment_fields(payment))


def _car_payment_dto(payment: Payment, driver_name: str | None) -> CarPaymentDTO:
    """Оплата в истории машины: поля оплаты плюс имя водителя, который платил."""
    return CarPaymentDTO(**_payment_fields(payment), driver_name=driver_name)


def _to_recognized(dto: RecognizedReceiptDTO | None) -> RecognizedReceipt:
    # RecognizedReceiptDTO уже без readable/note (см. libs/contracts) — readable
    # восстанавливаем по факту передачи, raw_text как ближайшее текстовое поле.
    if dto is None:
        return RecognizedReceipt(
            readable=False, amount=None, currency=None,
            paid_at=None, paid_at_raw=None, note=None,
        )
    return RecognizedReceipt(
        readable=True,
        amount=float(dto.amount) if dto.amount is not None else None,
        currency=dto.currency,
        paid_at=dto.paid_at,
        paid_at_raw=dto.paid_at.isoformat() if dto.paid_at else None,
        note=dto.raw_text,
    )


@router.post("/payments/recognize", response_model=RecognizedReceiptDTO)
async def recognize_receipt(
    file: UploadFile = File(...),
    _: str = Depends(require_core),
) -> RecognizedReceiptDTO:
    data = await file.read()
    media_type = file.content_type or media_type_for(file.filename)
    try:
        recognized = await ai_gateway.recognize_receipt(data, media_type)
    except Exception as exc:  # noqa: BLE001 — сбой ИИ не должен падать 500-кой
        raise DomainError("сервис распознавания недоступен", status_code=502) from exc
    return RecognizedReceiptDTO(
        readable=recognized.readable,
        amount=recognized.amount,
        currency=recognized.currency,
        paid_at=recognized.paid_at,
        note=recognized.note,
        raw_text=recognized.paid_at_raw,
    )


@router.post("/payments", response_model=PaymentResult)
async def create_payment(
    payload: PaymentCreate,
    session: AsyncSession = Depends(get_session),
    _: str = Depends(require_core),
) -> PaymentResult:
    # Дубль чека проверяем до записи — is_duplicate смотрит по всем водителям.
    if payload.receipt_hash and await pay.is_duplicate(session, payload.receipt_hash):
        raise Conflict("чек уже был")

    driver = await drivers_service.get_driver(session, payload.driver_id)
    if driver is None:
        raise NotFound(f"водитель {payload.driver_id} не найден")

    payment = await pay.create_payment(
        session,
        driver_id=payload.driver_id,
        car_id=driver.car_id,
        amount=payload.amount,
        paid_at=park_wall_time(payload.paid_at) if payload.paid_at else None,
        receipt_file_id=payload.receipt_file_id,
        receipt_path=payload.receipt_path,
        receipt_hash=payload.receipt_hash,
        recognized=_to_recognized(payload.recognized),
        receipt_kind=payload.receipt_kind,
        commit=False,
    )

    result = PaymentResult(payment=_payment_dto(payment))

    # Применяем к графику, только если он вообще есть у водителя (домен не переписываем).
    schedule = await sched.get_schedule(session, payload.driver_id, lock=True)
    if schedule is not None:
        applied = await sched.apply_payment(
            session, schedule, payload.amount, commit=False
        )
        result.periods_closed = applied.periods_closed
        result.paid_in_period = applied.paid_in_period
        result.remaining_current = applied.remaining_current
        result.next_due_date = applied.next_due_date

    await session.commit()
    await session.refresh(payment)
    result.payment = _payment_dto(payment)
    return result


@router.get("/drivers/{driver_id}/payments", response_model=list[PaymentDTO])
async def list_driver_payments(
    driver_id: int,
    session: AsyncSession = Depends(get_session),
    _: str = Depends(require_core),
) -> list[PaymentDTO]:
    payments = await pay.list_payments_by_driver(session, driver_id)
    return [_payment_dto(p) for p in payments]


@router.get("/cars/{car_id}/payments", response_model=list[CarPaymentDTO])
async def list_car_payments(
    car_id: int,
    limit: int = Query(default=50, ge=1, le=500),
    session: AsyncSession = Depends(get_session),
    _: str = Depends(require_core),
) -> list[CarPaymentDTO]:
    """Оплаты по машине от любого водителя, свежие первыми (limit 1..500)."""
    if await cars_service.get_car(session, car_id) is None:
        raise NotFound(f"машина {car_id} не найдена")
    rows = await pay.list_payments_by_car(session, car_id, limit=limit)
    return [_car_payment_dto(payment, name) for payment, name in rows]


# --- раздел «Оплаты»: список, сверка с чеком, правка, «Пересчитать» ----------


def _recognized(payment: Payment) -> dict[str, object]:
    """Что распознал ИИ по чеку — для сверки с записанной суммой."""
    try:
        data = json.loads(payment.recognized_data) if payment.recognized_data else {}
    except ValueError:
        data = {}
    data = data if isinstance(data, dict) else {}
    paid_at = None
    if data.get("paid_at"):
        try:
            paid_at = park_wall_time(datetime.fromisoformat(str(data["paid_at"]).replace("Z", "+00:00")))
        except ValueError:
            paid_at = None
    amount = data.get("amount")
    return {
        "recognized_amount": str(amount) if amount not in (None, "") else None,
        "recognized_paid_at": paid_at,
        "recognized_note": data.get("note") or None,
    }


def _admin_dto(payment: Payment, name: str | None, plate: str | None, epoch: datetime | None) -> PaymentAdminDTO:
    in_schedule = None if epoch is None else aware_utc(payment.created_at) >= epoch
    return PaymentAdminDTO(
        **_payment_fields(payment), **_recognized(payment),
        driver_name=name, car_plate=plate, in_current_schedule=in_schedule,
    )


async def _epochs(session: AsyncSession, driver_ids: set[int]) -> dict[int, datetime]:
    rows = await session.scalars(select(PaymentSchedule).where(PaymentSchedule.driver_id.in_(driver_ids)))
    return {r.driver_id: aware_utc(r.epoch_at or r.created_at) for r in rows}


@router.get("/payments", response_model=list[PaymentAdminDTO])
async def list_payments(
    driver_id: int | None = None,
    car_id: int | None = None,
    pending: bool = False,
    limit: int = Query(default=300, ge=1, le=1000),
    session: AsyncSession = Depends(get_session),
    _: str = Depends(require_core),
) -> list[PaymentAdminDTO]:
    """Все оплаты парка, свежие первыми. pending=true — правки, ждущие «Пересчитать»."""
    stmt = (
        select(Payment, Driver.full_name, Car.plate)
        .join(Driver, Driver.id == Payment.driver_id)
        .outerjoin(Car, Car.id == Payment.car_id)
        .order_by(Payment.created_at.desc(), Payment.id.desc())
        .limit(limit)
    )
    if driver_id is not None:
        stmt = stmt.where(Payment.driver_id == driver_id)
    if car_id is not None:
        stmt = stmt.where(Payment.car_id == car_id)
    if pending:
        stmt = stmt.where(Payment.applied_amount.is_not(None))
    rows = (await session.execute(stmt)).all()
    epochs = await _epochs(session, {p.driver_id for p, _, _ in rows})
    return [_admin_dto(p, name, plate, epochs.get(p.driver_id)) for p, name, plate in rows]


async def _one(session: AsyncSession, payment_id: int) -> PaymentAdminDTO:
    row = (
        await session.execute(
            select(Payment, Driver.full_name, Car.plate)
            .join(Driver, Driver.id == Payment.driver_id)
            .outerjoin(Car, Car.id == Payment.car_id)
            .where(Payment.id == payment_id)
        )
    ).first()
    if row is None:
        raise NotFound("оплата не найдена")
    payment, name, plate = row
    epochs = await _epochs(session, {payment.driver_id})
    return _admin_dto(payment, name, plate, epochs.get(payment.driver_id))


@router.get("/payments/{payment_id}", response_model=PaymentAdminDTO)
async def get_payment(
    payment_id: int,
    session: AsyncSession = Depends(get_session),
    _: str = Depends(require_core),
) -> PaymentAdminDTO:
    return await _one(session, payment_id)


@router.patch("/payments/{payment_id}", response_model=PaymentAdminDTO)
async def update_payment(
    payment_id: int,
    payload: PaymentUpdate,
    session: AsyncSession = Depends(get_session),
    actor: int = Depends(require_perm("payments")),
) -> PaymentAdminDTO:
    """Исправить сумму или дату оплаты. График не трогаем — для этого «Пересчитать»."""
    await payment_edits.edit_payment(
        session, payment_id, fields=payload.model_dump(exclude_unset=True), actor=actor
    )
    return await _one(session, payment_id)


@router.post("/drivers/{driver_id}/payments/cash", response_model=ScheduleChangeDTO, status_code=201)
async def add_cash_payment(
    driver_id: int,
    payload: CashPaymentCreate,
    request: Request,
    session: AsyncSession = Depends(get_session),
    actor: int = Depends(require_perm("payments")),
) -> ScheduleChangeDTO:
    """Записать наличные: график, просрочка и блокировка — как при оплате по чеку."""
    payment, change = await debts.add_cash(
        session, driver_id, amount=payload.amount, paid_at=payload.paid_at, note=payload.note,
        actor=actor, now=datetime.now(timezone.utc),
    )
    audit.detail(request.scope, payment_id=payment.id, amount=str(payment.amount))
    schedule = await sched.get_schedule(session, driver_id)
    return schedule_change_dto(change, schedule, _payment_dto(payment))


@router.delete("/payments/{payment_id}", response_model=ScheduleChangeDTO)
async def delete_cash_payment(
    payment_id: int,
    request: Request,
    session: AsyncSession = Depends(get_session),
    _: int = Depends(require_perm("payments")),
) -> ScheduleChangeDTO:
    """Удалить ошибочно записанные наличные; оплаты по чекам не удаляются."""
    payment, change = await debts.delete_cash(session, payment_id, now=datetime.now(timezone.utc))
    audit.detail(request.scope, driver_id=payment.driver_id, amount=str(payment.amount))
    return schedule_change_dto(change, await sched.get_schedule(session, payment.driver_id))


@router.post("/drivers/{driver_id}/recalculate", response_model=RecalcResultDTO)
async def recalculate_driver(
    driver_id: int,
    session: AsyncSession = Depends(get_session),
    _: int = Depends(require_perm("payments")),
) -> RecalcResultDTO:
    """«Пересчитать»: применить правки оплат к графику, заново посчитать
    просрочку и решить блокировку двигателя за неоплату."""
    result = await payment_edits.recalculate(session, driver_id)
    schedule = await sched.get_schedule(session, driver_id)
    return RecalcResultDTO(
        applied=result.applied, outside=result.outside, delta=result.delta,
        before=schedule_status_dto(result.before, schedule) if result.before else None,
        after=schedule_status_dto(result.after, schedule) if result.after else None,
        engine=result.engine, engine_text=result.engine_text,
    )
