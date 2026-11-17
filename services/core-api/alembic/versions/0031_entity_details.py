"""Карточки водителя и машины: паспорт, права, параметры машины.

До этого у водителя хранились только ФИО, телефон и ИНН, у машины — номер и
марка: паспорт, удостоверение, VIN, техпаспорт и прочее держали в голове или
в переписке. Все колонки необязательные — старые записи остаются как были.
Плюс комментарий к оплате: зачем правили сумму.

Аддитивно и обратимо.

Revision ID: 0031_entity_details
Revises: 0030_edit_rights
Create Date: 2026-11-17
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0031_entity_details"
down_revision: Union[str, None] = "0030_edit_rights"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

DRIVER_COLUMNS = (
    ("birth_date", sa.Date()),
    ("address", sa.Text()),
    ("emergency_contact", sa.String(length=256)),
    ("passport_number", sa.String(length=32)),
    ("passport_issued_by", sa.String(length=128)),
    ("passport_issued_on", sa.Date()),
    ("passport_expires_on", sa.Date()),
    ("license_number", sa.String(length=32)),
    ("license_categories", sa.String(length=32)),
    ("license_issued_on", sa.Date()),
    ("license_expires_on", sa.Date()),
    ("note", sa.Text()),
)

CAR_COLUMNS = (
    ("year", sa.Integer()),
    ("color", sa.String(length=32)),
    ("vin", sa.String(length=32)),
    ("sts_number", sa.String(length=32)),
    ("registered_owner", sa.String(length=256)),
    ("fuel_type", sa.String(length=16)),
    ("transmission", sa.String(length=16)),
    ("osago_until", sa.Date()),
    ("note", sa.Text()),
)


def upgrade() -> None:
    for name, type_ in DRIVER_COLUMNS:
        op.add_column("drivers", sa.Column(name, type_, nullable=True))
    for name, type_ in CAR_COLUMNS:
        op.add_column("cars", sa.Column(name, type_, nullable=True))
    op.add_column("payments", sa.Column("note", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("payments", "note")
    for name, _ in reversed(CAR_COLUMNS):
        op.drop_column("cars", name)
    for name, _ in reversed(DRIVER_COLUMNS):
        op.drop_column("drivers", name)
