"""DTO водителей и приглашений."""
from __future__ import annotations

from datetime import date, datetime
from typing import Literal
from decimal import Decimal

from pydantic import Field

from .common import DTO


class DriverDTO(DTO):
    id: int
    tg_user_id: int
    full_name: str
    phone: str | None = None
    inn: str | None = None
    selfie_file_id: str | None = None
    selfie_path: str | None = None
    car_id: int | None = None
    car_plate: str | None = None
    active: bool = True
    fired_at: datetime | None = None
    created_at: datetime | None = None
    selfie_rev: str | None = None
    birth_date: date | None = None
    address: str | None = None
    emergency_contact: str | None = None
    passport_number: str | None = None
    passport_issued_by: str | None = None
    passport_issued_on: date | None = None
    passport_expires_on: date | None = None
    license_number: str | None = None
    license_categories: str | None = None
    license_issued_on: date | None = None
    license_expires_on: date | None = None
    note: str | None = None


class DriverOverviewDTO(DTO):
    """Карточка водителя в разделе «Водители»: всё главное без перехода."""

    id: int
    full_name: str
    phone: str | None = None
    has_selfie: bool = False
    selfie_rev: str | None = None
    active: bool = True
    hired_at: datetime | None = None
    fired_at: datetime | None = None
    car_id: int | None = None
    car_plate: str | None = None
    car_model: str | None = None
    payments_count: int = 0
    total_paid: Decimal = Decimal(0)
    last_payment_at: datetime | None = None  # дата из чека, а если её нет — время приёма
    last_payment_amount: Decimal | None = None
    schedule_amount: Decimal | None = None  # None — графика нет
    schedule_period: str | None = None
    next_payment_due: datetime | None = None
    payment_overdue_days: int = 0
    payment_debt: Decimal = Decimal(0)
    last_inspection_at: datetime | None = None
    inspection_due_on: date | None = None  # None — фотоконтроль не нужен (нет машины)
    inspection_overdue_days: int = 0
    inspection_days_left: int | None = None
    unpaid_fines: int = 0


class DriverCarTotalDTO(DTO):
    """Сколько водитель заплатил за одну машину."""

    car_id: int | None = None
    car_plate: str | None = None
    is_current: bool = False
    payments_count: int = 0
    total: Decimal = Decimal("0.00")


class DriverStatsDTO(DTO):
    payments_count: int = 0
    total_paid: Decimal = Decimal("0.00")
    last_payment_at: datetime | None = None
    by_car: list[DriverCarTotalDTO] = []  # текущая машина первой


class DriverWithStats(DTO):
    driver: DriverDTO
    stats: DriverStatsDTO


class DriverRegister(DTO):
    code: str
    tg_user_id: int
    full_name: str
    phone: str
    inn: str | None = None
    selfie_file_id: str | None = None
    selfie_path: str | None = None


class DriverUpdate(DTO):
    """Правка данных водителя: передаются только изменённые поля, пустое стирает."""

    full_name: str | None = None
    phone: str | None = None
    inn: str | None = None
    birth_date: date | None = None
    address: str | None = None
    emergency_contact: str | None = Field(default=None, max_length=256)
    passport_number: str | None = Field(default=None, max_length=32)
    passport_issued_by: str | None = Field(default=None, max_length=128)
    passport_issued_on: date | None = None
    passport_expires_on: date | None = None
    license_number: str | None = Field(default=None, max_length=32)
    license_categories: str | None = Field(default=None, max_length=32)
    license_issued_on: date | None = None
    license_expires_on: date | None = None
    note: str | None = None


class PhotoScheduleUpdate(DTO):
    """Перенос срока фотоконтроля водителя (локальная дата парка)."""

    next_due_on: date


class MeDTO(DTO):
    role: str
    driver: DriverDTO | None = None
    # Только для admin: разделы, где можно править, и владелец ли это.
    permissions: list[str] = []
    is_owner: bool = False


class InvitationDTO(DTO):
    code: str
    car_id: int
    expires_at: datetime
    ttl_label: str


class InviteCheckDTO(DTO):
    ok: bool
    problem: str | None = None
    car_id: int | None = None
    car_plate: str | None = None


class AccessSectionDTO(DTO):
    key: str
    label: str
    hint: str


class AdminUserDTO(DTO):
    """Пользователь админки. Владельцы (ADMIN_IDS) — is_owner, их права не меняются."""

    tg_user_id: int
    name: str | None = None
    is_owner: bool = False
    active: bool = True
    permissions: list[str] = []
    created_at: datetime | None = None
    updated_at: datetime | None = None


class AdminUsersDTO(DTO):
    sections: list[AccessSectionDTO]
    users: list[AdminUserDTO]


class AdminUserSave(DTO):
    tg_user_id: int
    name: str | None = None
    permissions: list[str] = []
    active: bool = True


# Фото документов водителя: по строке на сторону. Порядок — как бот их просит.
DRIVER_DOC_KINDS = ("passport_front", "passport_back", "license_front", "license_back")
DriverDocKind = Literal["passport_front", "passport_back", "license_front", "license_back"]


class DriverDocumentSubmit(DTO):
    """Фото документа от бота: водитель прислал снимок, бот передаёт file_id."""

    kind: DriverDocKind
    file_id: str = Field(min_length=1, max_length=256)
    file_kind: Literal["photo", "document"] = "photo"


class DriverDocumentDTO(DTO):
    """Фото документа и что из него прочитал ИИ.

    status: pending — распознаётся, done — прочитано, unreadable — ИИ не смог
    прочитать документ, failed — сервис распознавания не ответил.
    """

    id: int
    driver_id: int
    kind: str
    file_rev: str | None = None
    status: str
    recognized: dict | None = None
    error: str | None = None
    recognized_at: datetime | None = None
    source: str  # bot | web
    uploaded_by: int | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None
