"""Мелкие общие хелперы сборки DTO из ORM в роутерах."""
from __future__ import annotations

import hashlib
from datetime import datetime, timezone


def utc(dt: datetime | None) -> datetime | None:
    """SQLite в тестах отдаёт naive datetime — приводим к UTC для контракта."""
    if dt is not None and dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


def file_rev(file_id: str | None) -> str | None:
    """Короткая метка файла для адреса картинки: после замены фото адрес другой
    и браузер не покажет старое из кэша (медиа отдаётся с max-age)."""
    if not file_id:
        return None
    return hashlib.sha1(file_id.encode()).hexdigest()[:10]


# Анкета водителя (0031): одинаково уходит в DriverDTO из всех роутеров.
DRIVER_PROFILE_FIELDS = (
    "birth_date", "address", "emergency_contact",
    "passport_number", "passport_issued_by", "passport_issued_on", "passport_expires_on",
    "license_number", "license_categories", "license_issued_on", "license_expires_on",
    "note",
)
