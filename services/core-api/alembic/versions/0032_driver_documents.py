"""Фото документов водителя (паспорт, права) и распознанное ИИ.

Аддитивно и обратимо.

Revision ID: 0032_driver_documents
Revises: 0031_entity_details
Create Date: 2026-11-17
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0032_driver_documents"
down_revision: Union[str, None] = "0031_entity_details"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "driver_documents",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("driver_id", sa.Integer(), sa.ForeignKey("drivers.id", ondelete="CASCADE"), nullable=False),
        sa.Column("kind", sa.String(length=24), nullable=False),
        sa.Column("file_id", sa.String(length=256), nullable=False),
        sa.Column("file_kind", sa.String(length=16), server_default="photo", nullable=False),
        sa.Column("status", sa.String(length=16), server_default="pending", nullable=False),
        sa.Column("recognized", sa.JSON(), nullable=True),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("recognized_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("source", sa.String(length=8), nullable=False),
        sa.Column("uploaded_by", sa.BigInteger(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("driver_id", "kind", name="uq_driver_document_kind"),
    )
    op.create_index("ix_driver_documents_driver_id", "driver_documents", ["driver_id"])


def downgrade() -> None:
    op.drop_index("ix_driver_documents_driver_id", table_name="driver_documents")
    op.drop_table("driver_documents")
