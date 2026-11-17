"""Фото документов водителя и распознавание их ИИ.

Распознавание идёт в фоне после ответа: ИИ думает до двух минут, а бот ждёт
сервер 30 секунд. Прочитанное хранится при фото; в анкету водителя ИИ пишет
только в ПУСТЫЕ поля — то, что админ уже ввёл, не перетирается, расхождение
он видит на странице и решает сам.
"""
from __future__ import annotations

import logging
from datetime import date, datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.clients import doc_ai
from app.clients.bot_media import BotMediaError, fetch_media
from app.db.base import async_session_maker
from app.db.models import Driver, DriverDocument
from app.domain import edits
from app.errors import DomainError, NotFound

log = logging.getLogger(__name__)

# Подменяется в тестах: фоновая задача открывает свою сессию.
session_factory = async_session_maker

# Поле с фото → поле анкеты. ФИО не подставляем никогда: оно есть с регистрации,
# расхождение — повод для проверки, а не для молчаливой замены.
FIELD_MAP = {
    "passport": {
        "document_number": "passport_number",
        "issued_by": "passport_issued_by",
        "issued_on": "passport_issued_on",
        "expires_on": "passport_expires_on",
        "birth_date": "birth_date",
        "personal_number": "inn",
    },
    "license": {
        "document_number": "license_number",
        "categories": "license_categories",
        "issued_on": "license_issued_on",
        "expires_on": "license_expires_on",
        "birth_date": "birth_date",
    },
}

_IMAGE_TYPES = {"image/jpeg", "image/png", "image/webp"}


async def list_for(session: AsyncSession, driver_id: int) -> list[DriverDocument]:
    rows = await session.scalars(select(DriverDocument).where(DriverDocument.driver_id == driver_id))
    order = {k: i for i, k in enumerate(("passport_front", "passport_back", "license_front", "license_back"))}
    return sorted(rows.all(), key=lambda d: order.get(d.kind, 99))


async def get(session: AsyncSession, driver_id: int, kind: str) -> DriverDocument | None:
    return await session.scalar(
        select(DriverDocument).where(DriverDocument.driver_id == driver_id, DriverDocument.kind == kind)
    )


async def save(
    session: AsyncSession,
    driver: Driver,
    *,
    kind: str,
    file_id: str,
    file_kind: str,
    source: str,
    uploaded_by: int | None,
) -> DriverDocument:
    """Новое фото стороны документа (старое заменяется) — ждёт распознавания."""
    doc = await get(session, driver.id, kind)
    if doc is None:
        doc = DriverDocument(driver_id=driver.id, kind=kind)
        session.add(doc)
    doc.file_id = file_id
    doc.file_kind = file_kind
    doc.source = source
    doc.uploaded_by = uploaded_by
    doc.status = "pending"
    doc.recognized = None
    doc.error = None
    doc.recognized_at = None
    doc.updated_at = datetime.now(timezone.utc)
    await session.commit()
    await session.refresh(doc)
    return doc


async def mark_pending(session: AsyncSession, doc: DriverDocument) -> DriverDocument:
    doc.status = "pending"
    doc.error = None
    await session.commit()
    await session.refresh(doc)
    return doc


async def delete(session: AsyncSession, driver_id: int, kind: str) -> None:
    doc = await get(session, driver_id, kind)
    if doc is None:
        raise NotFound("такого фото нет")
    await session.delete(doc)
    await session.commit()


def _empty(value: object) -> bool:
    return value is None or (isinstance(value, str) and not value.strip())


def fill_candidates(driver: Driver, group: str, recognized: dict) -> dict:
    """Что из прочитанного можно молча вписать в анкету: только пустые поля и
    только непротиворечивые даты."""
    fields: dict = {}
    for src, dst in FIELD_MAP[group].items():
        value = recognized.get(src)
        if value is None or not _empty(getattr(driver, dst)):
            continue
        if dst.endswith(("_on", "_date")):
            value = date.fromisoformat(value)
        fields[dst] = value
    born = fields.get("birth_date")
    if born is not None and not (date(1930, 1, 1) <= born <= date.today()):
        fields.pop("birth_date")
    for issued, expires in (("passport_issued_on", "passport_expires_on"), ("license_issued_on", "license_expires_on")):
        start = fields.get(issued, getattr(driver, issued))
        end = fields.get(expires, getattr(driver, expires))
        if start and end and end < start:
            fields.pop(issued, None)
            fields.pop(expires, None)
    return fields


def _failure_text(exc: Exception) -> str:
    if isinstance(exc, BotMediaError):
        return "фото недоступно в Telegram"
    if isinstance(exc, ValueError):
        return str(exc)[:300]
    return "сервис распознавания не ответил — попробуйте ещё раз"


async def recognize(document_id: int) -> None:
    """Фоновая задача: прочитать фото и вписать прочитанное в пустые поля анкеты."""
    async with session_factory() as session:
        doc = await session.get(DriverDocument, document_id)
        if doc is None:
            return
        file_id, kind = doc.file_id, doc.kind
        try:
            data, content_type = await fetch_media(file_id)
            media_type = content_type.split(";", 1)[0].strip().lower()
            if media_type not in _IMAGE_TYPES:
                raise ValueError("это не фото — распознать нельзя")
            recognized = await doc_ai.recognize_document(kind, data, media_type)
        except Exception as exc:  # noqa: BLE001 — любая неудача сервиса = «не удалось»
            log.warning("распознавание документа %s: %s", document_id, exc)
            await session.refresh(doc)
            if doc.file_id == file_id:
                doc.status = "failed"
                doc.error = _failure_text(exc)
                await session.commit()
            return

        await session.refresh(doc)
        if doc.file_id != file_id:
            return  # пока читали, фото заменили — его распознает своя задача
        doc.recognized = recognized
        doc.recognized_at = datetime.now(timezone.utc)
        doc.status = "done" if recognized.get("readable") else "unreadable"
        doc.error = None if recognized.get("readable") else (recognized.get("note") or "ИИ не смог прочитать документ")
        driver = await session.get(Driver, doc.driver_id)
        fields = fill_candidates(driver, doc_ai.group_of(kind), recognized) if driver and recognized.get("readable") else {}
        if not fields:
            await session.commit()
            return
        try:
            await edits.update_driver(session, driver, fields)  # коммитит и документ
        except DomainError as exc:
            await session.rollback()
            doc = await session.get(DriverDocument, document_id)
            if doc is not None:
                doc.recognized, doc.recognized_at, doc.status = recognized, datetime.now(timezone.utc), "done"
                doc.error = f"прочитано, но в анкету не вписано: {exc.detail}"
                await session.commit()
