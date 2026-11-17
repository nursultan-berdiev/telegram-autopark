"""DTO машин и их состояния."""
from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal

from pydantic import Field

from .common import DTO


class CarDTO(DTO):
    id: int
    plate: str
    model: str | None = None
    status: str
    photo_file_id: str | None = None
    photo_path: str | None = None
    created_at: datetime | None = None
    driver_id: int | None = None
    driver_name: str | None = None
    # Метка фото для адреса картинки: после замены браузер не покажет старое из кэша.
    photo_rev: str | None = None
    year: int | None = None
    color: str | None = None
    vin: str | None = None
    sts_number: str | None = None
    registered_owner: str | None = None
    fuel_type: str | None = None
    transmission: str | None = None
    osago_until: date | None = None
    note: str | None = None


class CarOverviewDTO(DTO):
    """Карточка машины на главной админки: всё, что видно без перехода в машину."""

    id: int
    plate: str
    model: str | None = None
    status: str
    has_photo: bool = False
    photo_rev: str | None = None
    driver_id: int | None = None
    driver_name: str | None = None
    last_payment_at: datetime | None = None  # дата из чека, а если её нет — время приёма
    last_payment_amount: Decimal | None = None
    next_payment_due: datetime | None = None  # None — у водителя нет графика
    payment_overdue_days: int = 0
    payment_debt: Decimal = Decimal(0)
    online: bool = False
    engine_blocked: bool = False  # по телеметрии трекера
    block_status: str | None = None  # действующая команда блокировки, если есть
    block_source: str | None = None  # manual / overdue / fines / photo
    last_inspection_at: datetime | None = None
    inspection_due_on: date | None = None  # None — водителя нет, фотоконтроль не нужен
    inspection_overdue_days: int = 0
    inspection_days_left: int | None = None  # до срока по часам парка; <0 — просрочен
    unpaid_fines: int = 0
    open_alerts: int = 0


class CarCreate(DTO):
    plate: str
    model: str | None = None
    photo_file_id: str | None = None
    photo_path: str | None = None


class CarUpdate(DTO):
    """Правка машины: передаются только изменённые поля, пустое значение стирает поле."""

    plate: str | None = None
    model: str | None = None
    year: int | None = None
    color: str | None = Field(default=None, max_length=32)
    vin: str | None = Field(default=None, max_length=32)
    sts_number: str | None = Field(default=None, max_length=32)
    registered_owner: str | None = Field(default=None, max_length=256)
    fuel_type: str | None = None
    transmission: str | None = None
    osago_until: date | None = None
    note: str | None = None


class CarStateDTO(DTO):
    """Снимок «где машина сейчас».

    online и last_point_age_seconds в БД не хранятся — считаются от last_ts,
    иначе офлайн машины остались бы «онлайн» навсегда (см. plan/02).
    """

    car_id: int
    tracker_id: int | None = None
    last_ts: datetime | None = None
    lat: float | None = None
    lon: float | None = None
    speed_knots: float | None = None
    ignition: bool | None = None
    motion: bool | None = None
    odometer_km: Decimal | None = None
    odometer_tracker_id: int | None = None
    odometer_trusted: bool = True
    engine_blocked: bool = False
    last_command: str | None = None
    online: bool = False
    last_point_age_seconds: int | None = None


class TrackerDTO(DTO):
    id: int
    car_id: int
    provider: str
    external_id: str
    config: dict | None = None
    active: bool = True


class TrackerUpsert(DTO):
    provider: str = "traccar"
    external_id: str
    config: dict | None = None
