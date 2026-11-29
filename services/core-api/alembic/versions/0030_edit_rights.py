"""Права по разделам в админке и правка оплат с пересчётом графика.

* admin_users — пользователи админки кроме владельцев (те в ADMIN_IDS);
* payments: original_amount / applied_amount / edited_at / edited_by — правка
  суммы и признак «правка ещё не пересчитана в графике»;
* payment_schedules.epoch_at — момент последней установки условий графика.
  Старым строкам ставим последний PUT графика из audit_log, иначе created_at.

Аддитивно и обратимо.

Revision ID: 0030_edit_rights
Revises: 0029_overview_indexes
Create Date: 2026-11-17
"""
import json
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0030_edit_rights"
down_revision: Union[str, None] = "0029_overview_indexes"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "admin_users",
        sa.Column("tg_user_id", sa.BigInteger(), primary_key=True, autoincrement=False),
        sa.Column("name", sa.String(length=128), nullable=True),
        sa.Column("permissions", sa.JSON(), nullable=False),
        sa.Column("active", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column("created_by", sa.BigInteger(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column("payments", sa.Column("original_amount", sa.Numeric(12, 2), nullable=True))
    op.add_column("payments", sa.Column("applied_amount", sa.Numeric(12, 2), nullable=True))
    op.add_column("payments", sa.Column("edited_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("payments", sa.Column("edited_by", sa.BigInteger(), nullable=True))
    op.add_column("payment_schedules", sa.Column("epoch_at", sa.DateTime(timezone=True), nullable=True))

    # Эпоха старых графиков: последний успешный PUT /drivers/{id}/schedule из
    # аудита (бот и веб пишут туда оба), иначе момент создания строки.
    bind = op.get_bind()
    rows = bind.execute(sa.text(
        "SELECT params, created_at FROM audit_log "
        "WHERE method = 'PUT' AND path = '/drivers/{driver_id}/schedule' AND status_code < 300"
    )).fetchall()
    last_put: dict[int, object] = {}
    for params, created_at in rows:
        data = json.loads(params) if isinstance(params, str) else (params or {})
        try:
            driver_id = int(data.get("driver_id"))
        except (TypeError, ValueError):
            continue
        if driver_id not in last_put or created_at > last_put[driver_id]:
            last_put[driver_id] = created_at
    for driver_id, at in last_put.items():
        bind.execute(
            sa.text("UPDATE payment_schedules SET epoch_at = :at WHERE driver_id = :d AND created_at <= :at"),
            {"at": at, "d": driver_id},
        )
    bind.execute(sa.text("UPDATE payment_schedules SET epoch_at = created_at WHERE epoch_at IS NULL"))


def downgrade() -> None:
    op.drop_column("payment_schedules", "epoch_at")
    op.drop_column("payments", "edited_by")
    op.drop_column("payments", "edited_at")
    op.drop_column("payments", "applied_amount")
    op.drop_column("payments", "original_amount")
    op.drop_table("admin_users")
