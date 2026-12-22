"""ORM-модели предметной области.

Схема покрывает весь Этап 1: автомобили, водители, приглашения,
графики платежей и платежи. Отдельные модули этапов работают с этими
таблицами по мере реализации.
"""
from __future__ import annotations

import enum
from datetime import date, datetime

from sqlalchemy import (
    JSON,
    BigInteger,
    Date,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    false,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


class CarStatus(str, enum.Enum):
    free = "free"
    occupied = "occupied"


class InviteStatus(str, enum.Enum):
    active = "active"
    used = "used"
    expired = "expired"


class SchedulePeriod(str, enum.Enum):
    """Тип периодичности графика (гибкая настройка — FR-SCH-3)."""

    daily = "daily"
    weekly = "weekly"
    monthly = "monthly"
    custom = "custom"  # произвольный интервал в днях (см. interval_days)


class PaymentStatus(str, enum.Enum):
    confirmed = "confirmed"


class Car(Base):
    __tablename__ = "cars"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    plate: Mapped[str] = mapped_column(String(32), unique=True)
    model: Mapped[str | None] = mapped_column(String(128), nullable=True)
    photo_file_id: Mapped[str | None] = mapped_column(String(256), nullable=True)
    photo_path: Mapped[str | None] = mapped_column(String(512), nullable=True)
    status: Mapped[CarStatus] = mapped_column(
        Enum(CarStatus, name="car_status"), default=CarStatus.free
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    # Паспорт машины (0031). Всё необязательное: у старых машин пусто.
    year: Mapped[int | None] = mapped_column(Integer, nullable=True)
    color: Mapped[str | None] = mapped_column(String(32), nullable=True)
    vin: Mapped[str | None] = mapped_column(String(32), nullable=True)
    sts_number: Mapped[str | None] = mapped_column(String(32), nullable=True)
    registered_owner: Mapped[str | None] = mapped_column(String(256), nullable=True)
    fuel_type: Mapped[str | None] = mapped_column(String(16), nullable=True)
    transmission: Mapped[str | None] = mapped_column(String(16), nullable=True)
    osago_until: Mapped[date | None] = mapped_column(Date, nullable=True)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)

    driver: Mapped["Driver | None"] = relationship(
        back_populates="car", uselist=False
    )


class Driver(Base):
    __tablename__ = "drivers"
    __table_args__ = (
        # Гонка двух регистраций по одному инвайту иначе сажает двух водителей
        # в одну машину: проверка «свободна» — это check-then-act.
        Index(
            "uq_driver_active_car",
            "car_id",
            unique=True,
            postgresql_where=text("active AND car_id IS NOT NULL"),
            sqlite_where=text("active = 1 AND car_id IS NOT NULL"),
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    tg_user_id: Mapped[int] = mapped_column(BigInteger, unique=True, index=True)
    full_name: Mapped[str] = mapped_column(String(256))
    phone: Mapped[str] = mapped_column(String(32))
    inn: Mapped[str] = mapped_column(String(32))
    selfie_file_id: Mapped[str | None] = mapped_column(String(256), nullable=True)
    selfie_path: Mapped[str | None] = mapped_column(String(512), nullable=True)
    car_id: Mapped[int | None] = mapped_column(
        ForeignKey("cars.id", ondelete="SET NULL"), nullable=True
    )
    # Увольнение — это АРХИВИРОВАНИЕ, а не удаление: запись и вся история
    # платежей сохраняются (payments.driver_id стоит на CASCADE, удаление
    # водителя стёрло бы его выписку). Уволенный теряет доступ к боту,
    # машина освобождается, график останавливается.
    active: Mapped[bool] = mapped_column(default=True, server_default="true")
    fired_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    # Анкета водителя (0031): паспорт, удостоверение, контакты. Необязательно —
    # регистрация в боте по-прежнему просит только ФИО, телефон и ИНН.
    birth_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    address: Mapped[str | None] = mapped_column(Text, nullable=True)
    emergency_contact: Mapped[str | None] = mapped_column(String(256), nullable=True)
    passport_number: Mapped[str | None] = mapped_column(String(32), nullable=True)
    passport_issued_by: Mapped[str | None] = mapped_column(String(128), nullable=True)
    passport_issued_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    passport_expires_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    license_number: Mapped[str | None] = mapped_column(String(32), nullable=True)
    license_categories: Mapped[str | None] = mapped_column(String(32), nullable=True)
    license_issued_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    license_expires_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)

    car: Mapped["Car | None"] = relationship(back_populates="driver")
    schedule: Mapped["PaymentSchedule | None"] = relationship(
        back_populates="driver", uselist=False
    )
    payments: Mapped[list["Payment"]] = relationship(back_populates="driver")


class Invitation(Base):
    __tablename__ = "invitations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    code: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    car_id: Mapped[int] = mapped_column(ForeignKey("cars.id", ondelete="CASCADE"))
    created_by: Mapped[int] = mapped_column(BigInteger)  # tg id админа
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    status: Mapped[InviteStatus] = mapped_column(
        Enum(InviteStatus, name="invite_status"), default=InviteStatus.active
    )
    used_by: Mapped[int | None] = mapped_column(BigInteger, nullable=True)

    car: Mapped["Car"] = relationship()


class PaymentSchedule(Base):
    __tablename__ = "payment_schedules"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    driver_id: Mapped[int] = mapped_column(
        ForeignKey("drivers.id", ondelete="CASCADE"), unique=True
    )
    period: Mapped[SchedulePeriod] = mapped_column(
        Enum(SchedulePeriod, name="schedule_period")
    )
    interval_days: Mapped[int | None] = mapped_column(Integer, nullable=True)
    amount: Mapped[float] = mapped_column(Numeric(12, 2))
    # Внесено в счёт ТЕКУЩЕГО (ещё не закрытого) периода — частичная оплата.
    # Инвариант: 0 <= paid_in_period < amount (переплата сразу закрывает периоды).
    paid_in_period: Mapped[float] = mapped_column(
        Numeric(12, 2), default=0, server_default="0"
    )
    next_due_date: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    active: Mapped[bool] = mapped_column(default=True)
    # Локальная дата последнего напоминания — не чаще одного в день,
    # иначе при просрочке в 40 дней водитель получит 40 сообщений.
    last_reminded_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    # Локальные даты вечерних уведомлений у срока 22:00 — свой антиспам «раз в
    # день» для каждого (предупреждение за 15 мин и «блок включён»), чтобы
    # перезапуск бота около срока не отправил их повторно.
    last_warned_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    last_block_notice_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    # Когда условия графика задали последний раз (set_schedule обнуляет счёт):
    # оплаты раньше этого момента на текущий график не влияют, и их правка
    # пересчитывать его не должна. NULL у старых строк — считаем от created_at.
    epoch_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    driver: Mapped["Driver"] = relationship(back_populates="schedule")


class Payment(Base):
    __tablename__ = "payments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    driver_id: Mapped[int] = mapped_column(ForeignKey("drivers.id", ondelete="CASCADE"))
    car_id: Mapped[int | None] = mapped_column(
        ForeignKey("cars.id", ondelete="SET NULL"), index=True, nullable=True
    )
    amount: Mapped[float] = mapped_column(Numeric(12, 2))
    paid_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )  # дата/время из чека (распознано ИИ)
    receipt_file_id: Mapped[str | None] = mapped_column(String(256), nullable=True)
    receipt_path: Mapped[str | None] = mapped_column(String(512), nullable=True)
    # "photo" | "document" — чем чек пришёл в Telegram ("cash" — наличные, записал
    # админ, чека нет). Пересылать владельцу
    # file_id документа через send_photo нельзя (Telegram отвергнет), а чек
    # приходит и фотографией, и файлом (скриншот, PDF из банка).
    receipt_kind: Mapped[str] = mapped_column(
        String(16), default="photo", server_default="photo"
    )
    receipt_hash: Mapped[str | None] = mapped_column(
        String(64), index=True, nullable=True
    )  # для защиты от повторной отправки одного чека
    recognized_data: Mapped[str | None] = mapped_column(Text, nullable=True)  # JSON
    status: Mapped[PaymentStatus] = mapped_column(
        Enum(PaymentStatus, name="payment_status"), default=PaymentStatus.confirmed
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    # Правка суммы админом (чек распознан неверно). original_amount — как было
    # записано изначально; applied_amount — сколько из этой оплаты сейчас учтено
    # в графике: NULL значит «учтено как есть», не NULL — правка ждёт «Пересчитать».
    original_amount: Mapped[float | None] = mapped_column(Numeric(12, 2), nullable=True)
    applied_amount: Mapped[float | None] = mapped_column(Numeric(12, 2), nullable=True)
    edited_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    edited_by: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)  # зачем правили (0031)
    created_by: Mapped[int | None] = mapped_column(BigInteger, nullable=True)  # кто записал наличные

    driver: Mapped["Driver"] = relationship(back_populates="payments")


# --- Трекеры и телеметрия (миграция 0006) ---------------------------------


class TrackerProvider(str, enum.Enum):
    traccar = "traccar"


class Tracker(Base):
    __tablename__ = "trackers"
    __table_args__ = (
        UniqueConstraint("provider", "external_id", name="uq_tracker_provider_external"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    car_id: Mapped[int] = mapped_column(
        ForeignKey("cars.id", ondelete="CASCADE"), index=True
    )
    provider: Mapped[TrackerProvider] = mapped_column(
        Enum(TrackerProvider, name="tracker_provider"),
        default=TrackerProvider.traccar,
    )
    external_id: Mapped[str] = mapped_column(String(64))
    config: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    active: Mapped[bool] = mapped_column(default=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class Telemetry(Base):
    __tablename__ = "telemetry"
    __table_args__ = (Index("ix_telemetry_car_ts", "car_id", "ts"),)

    # BIGINT в SQLite не алиас rowid — автоинкремент в тестах без варианта не работает.
    id: Mapped[int] = mapped_column(
        BigInteger().with_variant(Integer, "sqlite"), primary_key=True
    )
    car_id: Mapped[int] = mapped_column(ForeignKey("cars.id", ondelete="CASCADE"))
    tracker_id: Mapped[int | None] = mapped_column(
        ForeignKey("trackers.id", ondelete="SET NULL"), nullable=True
    )
    ts: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    server_ts: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    lat: Mapped[float | None] = mapped_column(Float, nullable=True)
    lon: Mapped[float | None] = mapped_column(Float, nullable=True)
    speed_knots: Mapped[float | None] = mapped_column(Float, nullable=True)
    course: Mapped[float | None] = mapped_column(Float, nullable=True)
    altitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    valid: Mapped[bool] = mapped_column(default=True)
    ignition: Mapped[bool | None] = mapped_column(nullable=True)
    motion: Mapped[bool | None] = mapped_column(nullable=True)
    total_distance_km: Mapped[float | None] = mapped_column(
        Numeric(12, 3), nullable=True
    )
    engine_blocked: Mapped[bool | None] = mapped_column(nullable=True)
    status_raw: Mapped[str | None] = mapped_column(String(16), nullable=True)
    attributes: Mapped[dict | None] = mapped_column(JSON, nullable=True)


class CarState(Base):
    """Последний снимок машины.

    online здесь НЕ хранится: колонка не протухает сама, и гейт блокировки
    считал бы офлайн-машину живой (plan/02).
    """

    __tablename__ = "car_state"

    car_id: Mapped[int] = mapped_column(
        ForeignKey("cars.id", ondelete="CASCADE"), primary_key=True
    )
    tracker_id: Mapped[int | None] = mapped_column(
        ForeignKey("trackers.id", ondelete="SET NULL"), nullable=True
    )
    last_ts: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    lat: Mapped[float | None] = mapped_column(Float, nullable=True)
    lon: Mapped[float | None] = mapped_column(Float, nullable=True)
    speed_knots: Mapped[float | None] = mapped_column(Float, nullable=True)
    ignition: Mapped[bool | None] = mapped_column(nullable=True)
    motion: Mapped[bool | None] = mapped_column(nullable=True)
    odometer_km: Mapped[float | None] = mapped_column(Numeric(12, 3), nullable=True)
    # Пробег принадлежит ТРЕКЕРУ, а не машине: смена устройства обнуляет счётчик.
    odometer_tracker_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    odometer_trusted: Mapped[bool] = mapped_column(default=True, server_default="1")
    engine_blocked: Mapped[bool] = mapped_column(default=False, server_default="0")
    last_command: Mapped[str | None] = mapped_column(String(32), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


# --- Штрафы и обслуживание (миграция 0007) --------------------------------


class FineStatus(str, enum.Enum):
    unpaid = "unpaid"
    paid = "paid"


class Fine(Base):
    __tablename__ = "fines"
    __table_args__ = (
        Index("ix_fines_car_issued", "car_id", "issued_at"),
        # Список неоплаченных по всему парку — экран «все штрафы».
        Index("ix_fines_status_issued", "status", "issued_at"),
        # Импорт из внешнего источника идёт по расписанию: без этого повторный
        # прогон завёл бы тот же штраф второй раз.
        Index(
            "uq_fine_external_ref",
            "car_id",
            "external_ref",
            unique=True,
            sqlite_where=text("external_ref IS NOT NULL"),
            postgresql_where=text("external_ref IS NOT NULL"),
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    car_id: Mapped[int] = mapped_column(ForeignKey("cars.id", ondelete="CASCADE"))
    driver_id: Mapped[int | None] = mapped_column(
        ForeignKey("drivers.id", ondelete="SET NULL"), nullable=True
    )
    amount: Mapped[float | None] = mapped_column(Numeric(12, 2), nullable=True)
    # Со скидкой платят меньше и только в срок. Полная сумма остаётся в amount:
    # хранить одну цифру нельзя — после истечения скидки она станет неверной,
    # а пересчитать её будет нечем.
    amount_to_pay: Mapped[float | None] = mapped_column(Numeric(12, 2), nullable=True)
    discount_days_left: Mapped[int | None] = mapped_column(Integer, nullable=True)
    currency: Mapped[str | None] = mapped_column(String(8), nullable=True)
    issued_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    # Без статуса правило «N штрафов» не смогло бы закрыться никогда.
    status: Mapped[FineStatus] = mapped_column(
        Enum(FineStatus, name="fine_status"), default=FineStatus.unpaid
    )
    paid_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    source: Mapped[str] = mapped_column(String(32), default="manual", server_default="manual")
    external_ref: Mapped[str | None] = mapped_column(String(64), nullable=True)
    # Подробности нарушения: до 0015 склеивались в note, по которому нельзя было
    # ни собрать карточку, ни заплатить.
    article: Mapped[str | None] = mapped_column(String(64), nullable=True)
    violation_title: Mapped[str | None] = mapped_column(Text, nullable=True)
    place: Mapped[str | None] = mapped_column(Text, nullable=True)
    payment_code: Mapped[str | None] = mapped_column(String(32), nullable=True)
    protocol_kind: Mapped[str | None] = mapped_column(String(16), nullable=True)
    # Срок скидки идёт от вручения постановления. Не вручено — не идёт вовсе,
    # и discount_until остаётся пустым: выдумывать дату неоткуда.
    delivery_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    discount_until: Mapped[date | None] = mapped_column(Date, nullable=True)
    # Когда и каким источником штраф видели последний раз. Без этого факт
    # «пропал из ответа, значит оплачен» нечем объяснить постфактум.
    last_seen_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    last_seen_source: Mapped[str | None] = mapped_column(String(32), nullable=True)
    paid_by: Mapped[str | None] = mapped_column(String(16), nullable=True)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_by: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class MaintenanceItem(Base):
    __tablename__ = "maintenance_items"
    __table_args__ = (
        UniqueConstraint("car_id", "type", name="uq_maintenance_car_type"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    car_id: Mapped[int] = mapped_column(
        ForeignKey("cars.id", ondelete="CASCADE"), index=True
    )
    type: Mapped[str] = mapped_column(String(32))
    interval_km: Mapped[float] = mapped_column(Numeric(12, 3))
    last_service_km: Mapped[float] = mapped_column(Numeric(12, 3), default=0)
    # От какого трекера снята база: иначе смену устройства не поймать.
    last_service_tracker_id: Mapped[int | None] = mapped_column(
        ForeignKey("trackers.id", ondelete="SET NULL"), nullable=True
    )
    last_service_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_by: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


# --- Правила, алерты, команды (миграция 0008) -----------------------------


class RuleType(str, enum.Enum):
    overdue_payment = "overdue_payment"
    fines_count = "fines_count"
    maintenance_km = "maintenance_km"


class AlertType(str, enum.Enum):
    overdue_payment = "overdue_payment"
    fines_count = "fines_count"
    maintenance_km = "maintenance_km"
    # Системные: рождаются джобами/обработчиками, rule_id=NULL.
    command_unconfirmed = "command_unconfirmed"
    odometer_untrusted = "odometer_untrusted"
    new_fine = "new_fine"
    armed_block_fired = "armed_block_fired"  # взведённая блокировка сработала
    armed_block_failed = "armed_block_failed"  # взвод не удалось отправить на реле
    overdue_block_fired = "overdue_block_fired"  # авто-блокировка за неоплату сработала
    overdue_unblock = "overdue_unblock"  # оплата пришла — двигатель авто-разблокирован
    overdue_unblock_failed = "overdue_unblock_failed"  # авто-разблокировку не удалось отправить
    fines_block_fired = "fines_block_fired"  # авто-блокировка за штрафы сработала
    fines_unblock = "fines_unblock"  # штрафы погашены — двигатель авто-разблокирован
    fines_unblock_failed = "fines_unblock_failed"  # авто-разблокировку (штрафы) не удалось отправить
    photo_inspection_overdue = "photo_inspection_overdue"  # водитель пропустил фотоконтроль
    # Задел авто-блокировки за пропуск фотоконтроля (задача не включена, см. photo_enforcement).
    photo_block_fired = "photo_block_fired"
    photo_unblock = "photo_unblock"
    photo_unblock_failed = "photo_unblock_failed"


class AlertStatus(str, enum.Enum):
    open = "open"
    acknowledged = "acknowledged"
    resolved = "resolved"


class CommandType(str, enum.Enum):
    engine_stop = "engine_stop"
    engine_resume = "engine_resume"
    alarm_arm = "alarm_arm"
    alarm_disarm = "alarm_disarm"


class CommandStatus(str, enum.Enum):
    queued = "queued"
    blocked_by_safety = "blocked_by_safety"
    armed = "armed"  # ждёт, пока машина встанет; сработает по безопасной телеметрии
    sent = "sent"
    acked = "acked"
    unconfirmed = "unconfirmed"
    failed = "failed"


class CommandSource(str, enum.Enum):
    """Кто инициировал команду. Отдельный от requested_by признак: по нему
    авто-разблокировка снимает ТОЛЬКО свой блок и не трогает ручной (угон)."""

    manual = "manual"  # админ
    overdue = "overdue"  # авто-блокировка за неоплату аренды
    fines = "fines"  # авто-блокировка за неоплаченные штрафы
    photo = "photo"  # авто-блокировка за пропуск фотоконтроля (задел, не включена)


class Rule(Base):
    __tablename__ = "rules"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    car_id: Mapped[int | None] = mapped_column(
        ForeignKey("cars.id", ondelete="CASCADE"), nullable=True
    )  # NULL — правило на все машины
    type: Mapped[RuleType] = mapped_column(Enum(RuleType, name="rule_type"))
    params: Mapped[dict] = mapped_column(JSON, default=dict)
    enabled: Mapped[bool] = mapped_column(default=True)
    severity: Mapped[str] = mapped_column(String(16), default="warning", server_default="warning")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class Alert(Base):
    """Срабатывание правила или системное событие (rule_id=NULL)."""

    __tablename__ = "alerts"
    __table_args__ = (
        Index(
            "uq_alert_open_rule",
            "rule_id",
            "car_id",
            unique=True,
            sqlite_where=text("status = 'open' AND rule_id IS NOT NULL"),
            postgresql_where=text("status = 'open' AND rule_id IS NOT NULL"),
        ),
        Index(
            "uq_alert_open_sys",
            "car_id",
            "type",
            unique=True,
            sqlite_where=text("status = 'open' AND rule_id IS NULL"),
            postgresql_where=text("status = 'open' AND rule_id IS NULL"),
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    rule_id: Mapped[int | None] = mapped_column(
        ForeignKey("rules.id", ondelete="CASCADE"), nullable=True
    )
    car_id: Mapped[int] = mapped_column(
        ForeignKey("cars.id", ondelete="CASCADE"), index=True
    )
    type: Mapped[AlertType] = mapped_column(Enum(AlertType, name="alert_type"))
    severity: Mapped[str] = mapped_column(String(16), default="warning", server_default="warning")
    status: Mapped[AlertStatus] = mapped_column(
        Enum(AlertStatus, name="alert_status"), default=AlertStatus.open, index=True
    )
    triggered_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )  # момент ПЕРВОГО срабатывания: при повторе не трогаем
    last_seen_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    resolved_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    # Момент доставки админам. Хранится на сервере, а не в памяти бота, чтобы
    # уведомление ушло ровно один раз и не повторялось после перезапуска бота.
    notified_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    payload: Mapped[dict] = mapped_column(JSON, default=dict)
    action_taken: Mapped[str | None] = mapped_column(String(32), nullable=True)


class Command(Base):
    __tablename__ = "commands"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    car_id: Mapped[int] = mapped_column(
        ForeignKey("cars.id", ondelete="CASCADE"), index=True
    )
    tracker_id: Mapped[int | None] = mapped_column(
        ForeignKey("trackers.id", ondelete="SET NULL"), nullable=True
    )
    type: Mapped[CommandType] = mapped_column(Enum(CommandType, name="command_type"))
    status: Mapped[CommandStatus] = mapped_column(
        Enum(CommandStatus, name="command_status"), default=CommandStatus.queued
    )
    requested_by: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    # Инициатор: manual — админ, overdue — авто-блокировка за неоплату. Явная
    # колонка, а не requested_by IS NULL: по ней unblock_paid снимает ТОЛЬКО свой
    # блок и никогда не трогает ручной (защита при угоне).
    source: Mapped[str] = mapped_column(
        String(16), default="manual", server_default="manual"
    )
    alert_id: Mapped[int | None] = mapped_column(
        ForeignKey("alerts.id", ondelete="SET NULL"), nullable=True
    )
    safety_snapshot: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    result: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
    acked_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )


class PeriodicTask(Base):
    """Расписание фоновой задачи, редактируемое без передеплоя.

    Аналог PeriodicTask из django-celery-beat: планировщик читает таблицу,
    а не код, поэтому частота проверки штрафов меняется из админки.
    """

    __tablename__ = "periodic_tasks"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    # Имя задачи для человека, а task — точка входа для celery.
    name: Mapped[str] = mapped_column(String(128), unique=True)
    task: Mapped[str] = mapped_column(String(255))
    # Ровно один из двух способов задать период; проверяется в домене.
    interval_seconds: Mapped[int | None] = mapped_column(Integer, nullable=True)
    crontab: Mapped[str | None] = mapped_column(String(64), nullable=True)
    args: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    enabled: Mapped[bool] = mapped_column(default=True, server_default="true")
    # Планировщик перечитывает таблицу по этой отметке, а не каждый тик.
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
    last_run_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    total_run_count: Mapped[int] = mapped_column(Integer, default=0, server_default=text("0"))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class TaskRunStatus(str, enum.Enum):
    ok = "ok"
    failed = "failed"
    refused = "refused"


class TaskRun(Base):
    """Журнал прогонов.

    Отказ сервиса и «нарушений нет» — разные исходы: без этого различия
    заблокированная проверка выглядела бы как успешная и пустая.
    """

    __tablename__ = "task_runs"
    __table_args__ = (
        Index("ix_task_runs_task_started", "task", "started_at"),
        # Один незавершённый прогон на задачу: два одновременных нажатия
        # «Проверить сейчас» иначе поставили бы в очередь два обхода парка.
        Index(
            "uq_task_run_active",
            "task",
            unique=True,
            sqlite_where=text("finished_at IS NULL"),
            postgresql_where=text("finished_at IS NULL"),
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    task: Mapped[str] = mapped_column(String(255))
    periodic_task_id: Mapped[int | None] = mapped_column(
        ForeignKey("periodic_tasks.id", ondelete="SET NULL"), nullable=True
    )
    status: Mapped[TaskRunStatus] = mapped_column(
        Enum(TaskRunStatus, name="task_run_status")
    )
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    finished_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    detail: Mapped[str | None] = mapped_column(Text, nullable=True)
    payload: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    # Кто запустил прогон кнопкой из бота; у крона пусто.
    requested_by: Mapped[int | None] = mapped_column(BigInteger, nullable=True)


class AdminUser(Base):
    """Пользователь админки с правами по разделам.

    Владельцы — это ADMIN_IDS из окружения: у них все права и управление
    доступом, и через интерфейс их не изменить (иначе можно запереть себя).
    Здесь — остальные: вход в таблицу даёт просмотр, правка — по разделам.
    """

    __tablename__ = "admin_users"

    tg_user_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=False)
    name: Mapped[str | None] = mapped_column(String(128), nullable=True)
    # Ключи разделов из app/domain/access.SECTIONS — списком, чтобы новый раздел
    # не требовал миграции.
    permissions: Mapped[list] = mapped_column(JSON, default=list)
    active: Mapped[bool] = mapped_column(default=True, server_default="true")
    created_by: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class AdminLoginToken(Base):
    """Одноразовая ссылка для входа в веб-админку.

    Пароля у админов нет — личность подтверждает бот, а он уже знает
    Telegram-id. Токен хранится хешем: утечка таблицы не должна давать вход.
    """

    __tablename__ = "admin_login_tokens"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    tg_user_id: Mapped[int] = mapped_column(BigInteger)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    used_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class AuditLog(Base):
    """Единая лента действий администратора: кто, что, когда.

    Пишется централизованно (middleware) на успешных админ-мутациях — и из
    бота, и из веб-админки, т.к. оба ходят через одни эндпойнты. Раньше след
    «кто нажал» был размазан по доменным колонкам (`Command.requested_by`,
    `created_by` и т.п.); здесь — общий журнал. Храним шаблон маршрута и
    path-параметры, а не тело запроса: тела бывают с секретами/большие.
    """

    __tablename__ = "audit_log"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    actor_tg_user_id: Mapped[int | None] = mapped_column(
        BigInteger, nullable=True, index=True
    )
    source: Mapped[str] = mapped_column(String(8))  # bot | web
    method: Mapped[str] = mapped_column(String(8))
    path: Mapped[str] = mapped_column(String(128))  # шаблон маршрута (/cars/{car_id}/...)
    status_code: Mapped[int] = mapped_column(Integer)
    params: Mapped[dict | None] = mapped_column(JSON, nullable=True)  # path-параметры
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), index=True
    )


class OutboundMessage(Base):
    """Очередь исходящих сообщений в Telegram.

    celery (воркер/beat) не имеет доступа в Telegram — слать может только бот.
    Поэтому периодические задачи кладут сообщение сюда, а бот одной петлёй
    `drain_outbox` вычитывает неотправленные и шлёт. `attempts` ограничивает
    повторы: заблокировавший бота водитель иначе крутил бы очередь вечно.
    """

    __tablename__ = "outbound_messages"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    recipient_tg_user_id: Mapped[int] = mapped_column(BigInteger, index=True)
    # reminder | warn | block_notice | digest | announcement — для наблюдаемости и логов.
    kind: Mapped[str] = mapped_column(String(32))
    text: Mapped[str] = mapped_column(Text)
    # Чьё это письмо: удаление объявления снимает его ещё не ушедшую рассылку.
    announcement_id: Mapped[int | None] = mapped_column(
        ForeignKey("announcements.id", ondelete="SET NULL"), nullable=True, index=True
    )
    attempts: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), index=True
    )
    sent_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    # «Сдались»: постоянная ошибка (бот заблокирован/нет чата) или лимит попыток.
    # Отдельно от sent_at — чтобы потерянное уведомление было видно, а не выглядело
    # доставленным.
    failed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    # Намеренная отмена (удалили объявление) — отдельно от failed_at, чтобы в очереди
    # не путать её со сбоем доставки.
    cancelled_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )


class Announcement(Base):
    """Объявление парка: рассылается всем водителям и остаётся в истории.

    Удаление мягкое: ошибочное объявление пропадает из истории, но что и кому
    уже разослали, остаётся видно.
    """

    __tablename__ = "announcements"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    text: Mapped[str] = mapped_column(Text)
    created_by: Mapped[int] = mapped_column(BigInteger)  # tg id админа
    # Сколько водителей попало в рассылку в момент публикации.
    recipients: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), index=True
    )
    deleted_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )


class Document(Base):
    """Документ машины (ОСАГО, страховка, техпаспорт…) или общий документ парка.

    Файл живёт в Telegram и пересылается по file_id, как фото машин и чеки:
    байтов у нас нет, поэтому и предела загрузки Bot API (20 МБ) нет.
    """

    __tablename__ = "documents"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    # NULL — общий документ парка, его видят все водители.
    car_id: Mapped[int | None] = mapped_column(
        ForeignKey("cars.id", ondelete="CASCADE"), nullable=True, index=True
    )
    title: Mapped[str] = mapped_column(String(128))
    file_id: Mapped[str] = mapped_column(String(256))
    # "photo" | "document": file_id документа через send_photo Telegram не примет.
    file_kind: Mapped[str] = mapped_column(String(16))
    file_name: Mapped[str | None] = mapped_column(String(256), nullable=True)
    file_size: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_by: Mapped[int] = mapped_column(BigInteger)  # tg id админа
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


# --- Фотоконтроль состояния машины (миграция 0026) -------------------------


class PhotoSchedule(Base):
    """Срок очередного фотоконтроля водителя — по образцу графика платежей.

    Срок хранится, а не вычисляется из последней сдачи: иначе у водителя без
    единой сдачи (запуск фичи, наём) просрочка считалась бы с даты найма.
    """

    __tablename__ = "photo_schedules"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    driver_id: Mapped[int] = mapped_column(
        ForeignKey("drivers.id", ondelete="CASCADE"), unique=True
    )
    # Локальная дата парка: сдать нужно до конца этого дня.
    next_due_on: Mapped[date] = mapped_column(Date)
    # Антиспам «раз в день», как у напоминаний о платеже.
    last_reminded_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class PhotoInspection(Base):
    """Сданный фотоконтроль: шесть ракурсов и отчёт водителя о состоянии.

    Фото — Telegram file_id, как у фото машин и чеков.
    """

    __tablename__ = "photo_inspections"
    __table_args__ = (
        Index("ix_photo_inspections_driver_created", "driver_id", "created_at"),
        Index("ix_photo_inspections_car_created", "car_id", "created_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    driver_id: Mapped[int] = mapped_column(ForeignKey("drivers.id", ondelete="CASCADE"))
    # SET NULL: история осмотров переживает удаление машины, как платежи.
    car_id: Mapped[int | None] = mapped_column(
        ForeignKey("cars.id", ondelete="SET NULL"), nullable=True
    )
    front_file_id: Mapped[str] = mapped_column(String(256))
    rear_file_id: Mapped[str] = mapped_column(String(256))
    # Бока добавлены в 0027: у осмотров, сданных до неё, их нет. Новые сдачи без
    # них не примет контракт PhotoInspectionCreate.
    left_file_id: Mapped[str | None] = mapped_column(String(256), nullable=True)
    right_file_id: Mapped[str | None] = mapped_column(String(256), nullable=True)
    interior_front_file_id: Mapped[str] = mapped_column(String(256))
    interior_rear_file_id: Mapped[str] = mapped_column(String(256))
    has_issues: Mapped[bool] = mapped_column(default=False, server_default=false())
    comment: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class DriverDocument(Base):
    """Фото документа водителя (сторона паспорта или прав) и что из него прочитал ИИ.

    По строке на сторону: новое фото заменяет старое. Файл — Telegram file_id,
    как селфи. Распознанное хранится отдельно от полей водителя: ИИ заполняет
    только пустые поля, расхождения админ видит и решает сам.
    """

    __tablename__ = "driver_documents"
    __table_args__ = (UniqueConstraint("driver_id", "kind", name="uq_driver_document_kind"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    driver_id: Mapped[int] = mapped_column(ForeignKey("drivers.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(24))  # contracts.DRIVER_DOC_KINDS
    file_id: Mapped[str] = mapped_column(String(256))
    file_kind: Mapped[str] = mapped_column(String(16), default="photo", server_default="photo")
    # pending | done | unreadable | failed
    status: Mapped[str] = mapped_column(String(16), default="pending", server_default="pending")
    recognized: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    recognized_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    source: Mapped[str] = mapped_column(String(8))  # bot | web
    uploaded_by: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
