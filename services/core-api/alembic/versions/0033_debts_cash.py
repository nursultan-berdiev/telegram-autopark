"""Наличные от админа и исправление данных: срок 22:00, время чека, чьи штрафы.

* payments.created_by — кто записал наличные;
* графики, заведённые ботом, стояли на 06:00 (00:00 UTC) — переносим на 22:00 того
  же дня, как у заведённых в админке;
* paid_at: время с чека записано как UTC, хотя это часы парка, — сдвиг +6 часов.
  Правим только нетронутые оплаты: у исправленных вручную дата уже верная;
* штрафы из сервисов записывались на водителя, который ездит сейчас, даже если
  выписаны до него, — привязываем к тому, кто ездил в момент нарушения.

Колонка обратима; данные назад не откатываем — прежний код читает их верно.

Revision ID: 0033_debts_cash
Revises: 0032_driver_documents
Create Date: 2026-12-23
"""
import json
from datetime import datetime, timezone
from typing import Sequence, Union
from zoneinfo import ZoneInfo

from alembic import op
import sqlalchemy as sa

revision: str = "0033_debts_cash"
down_revision: Union[str, None] = "0032_driver_documents"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

PARK = ZoneInfo("Asia/Bishkek")
DUE_HOUR = 22


def due_at_22(due: datetime) -> datetime:
    return due.astimezone(PARK).replace(hour=DUE_HOUR, minute=0, second=0, microsecond=0)


def corrected_paid_at(recognized: str | None, paid_at: datetime | None) -> datetime | None:
    """Верный момент оплаты или None, если трогать запись не нужно."""
    if not recognized or paid_at is None:
        return None
    try:
        raw = json.loads(recognized).get("paid_at")
        parsed = datetime.fromisoformat(raw) if raw else None
    except (ValueError, AttributeError, TypeError):
        return None
    if parsed is None or parsed.tzinfo is not None or parsed.replace(tzinfo=timezone.utc) != paid_at:
        return None
    return parsed.replace(tzinfo=PARK)


def fine_driver(starts: list[tuple], fired: dict[int, datetime], car_id: int, at: datetime) -> int | None:
    """Кто ездил на машине в момент `at`. starts — (с какого момента, машина, водитель)."""
    for i, (since, car, driver) in enumerate(starts):
        if car != car_id or since > at:
            continue
        ends = [s for s, c, d in starts[i + 1 :] if c == car or d == driver][:1]
        if driver in fired and fired[driver] >= since:
            ends.append(fired[driver])
        if not ends or at < min(ends):
            return driver
    return None


def _fix_schedules(bind) -> None:
    rows = bind.execute(sa.text("SELECT id, next_due_date FROM payment_schedules WHERE active")).all()
    for id_, due in rows:
        if due_at_22(due) != due:
            bind.execute(
                sa.text("UPDATE payment_schedules SET next_due_date = :d WHERE id = :i"),
                {"d": due_at_22(due), "i": id_},
            )


def _fix_paid_at(bind) -> None:
    rows = bind.execute(sa.text("SELECT id, recognized_data, paid_at FROM payments")).all()
    for id_, recognized, paid_at in rows:
        right = corrected_paid_at(recognized, paid_at)
        if right is not None:
            bind.execute(
                sa.text("UPDATE payments SET paid_at = :p WHERE id = :i"), {"p": right, "i": id_}
            )


def _fix_fines(bind) -> None:
    drivers = bind.execute(
        sa.text("SELECT id, tg_user_id, car_id, active, created_at, fired_at FROM drivers")
    ).all()
    by_tg = {d.tg_user_id: d.id for d in drivers}
    starts = [
        (created_at, car_id, by_tg[used_by])
        for car_id, used_by, created_at in bind.execute(
            sa.text("SELECT car_id, used_by, created_at FROM invitations WHERE status = 'used'")
        ).all()
        if used_by in by_tg
    ]
    invited = {(car, driver) for _, car, driver in starts}
    starts += [
        (d.created_at, d.car_id, d.id)
        for d in drivers
        if d.active and d.car_id is not None and (d.car_id, d.id) not in invited
    ]
    starts.sort()
    fired = {d.id: d.fired_at for d in drivers if d.fired_at is not None}
    # Ручные не трогаем, как и те, где водителя выбрал админ (PATCH /fines/{id}).
    chosen = set()
    for (params,) in bind.execute(sa.text(
        "SELECT params FROM audit_log WHERE method = 'PATCH' AND path = '/fines/{fine_id}'"
    )).all():
        data = json.loads(params) if isinstance(params, str) else (params or {})
        chosen.add(str(data.get("fine_id")))
    for id_, car_id, driver_id, issued_at in bind.execute(
        sa.text("SELECT id, car_id, driver_id, issued_at FROM fines WHERE source <> 'manual'")
    ).all():
        right = fine_driver(starts, fired, car_id, issued_at)
        if right != driver_id and str(id_) not in chosen:
            bind.execute(
                sa.text("UPDATE fines SET driver_id = :d WHERE id = :i"), {"d": right, "i": id_}
            )


def upgrade() -> None:
    op.add_column("payments", sa.Column("created_by", sa.BigInteger(), nullable=True))
    bind = op.get_bind()
    _fix_schedules(bind)
    _fix_paid_at(bind)
    _fix_fines(bind)


def downgrade() -> None:
    op.drop_column("payments", "created_by")
