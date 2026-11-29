"""HTTP-клиент к медиа-серверу бота: Telegram file_id → байты.

Байтов файлов у core-api нет (фото, селфи, документы, фотоконтроль живут в
Telegram), скачать умеет только бот. Вынесено в отдельный модуль ради
мокаемости в тестах роутера media.
"""
from __future__ import annotations

import logging
from urllib.parse import quote

import httpx

from app.config import settings

log = logging.getLogger(__name__)


class BotMediaError(Exception):
    """Файл недоступен: нет файла в Telegram или бот недоступен."""

    def __init__(self, message: str, status_code: int = 502) -> None:
        super().__init__(message)
        self.status_code = status_code


async def fetch_media(file_id: str) -> tuple[bytes, str]:
    """Возвращает (байты, content-type); любую неудачу — через BotMediaError."""
    url = f"{settings.bot_media_url.rstrip('/')}/media/{quote(file_id, safe='')}"
    headers = {"Authorization": f"Bearer {settings.core_api_token}"}
    try:
        async with httpx.AsyncClient(timeout=settings.bot_media_timeout_seconds) as client:
            response = await client.get(url, headers=headers)
    except httpx.HTTPError as exc:
        raise BotMediaError(f"медиа-сервер бота недоступен: {exc}") from exc
    if response.status_code == 404:
        raise BotMediaError("файл не найден в Telegram")
    if response.status_code >= 400:
        raise BotMediaError(f"медиа-сервер бота вернул {response.status_code}")
    content_type = response.headers.get("content-type", "application/octet-stream")
    return response.content, content_type


async def upload_file(data: bytes, filename: str, content_type: str, *, as_document: bool = False) -> dict:
    """Файл из веб-админки → Telegram file_id через бота (у core-api нет токена бота).

    Ответ бота: file_id, file_kind (photo|document), file_name, file_size.
    """
    url = f"{settings.bot_media_url.rstrip('/')}/upload"
    headers = {"Authorization": f"Bearer {settings.core_api_token}"}
    files = {"file": (filename, data, content_type)}
    form = {"as": "document"} if as_document else {}
    # Отправка в Telegram дольше скачивания — даём запас.
    timeout = max(settings.bot_media_timeout_seconds, 60.0 if as_document else 30.0)
    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            response = await client.post(url, headers=headers, files=files, data=form)
    except httpx.HTTPError as exc:
        raise BotMediaError(f"медиа-сервер бота недоступен: {exc}") from exc
    if response.status_code in (413, 415, 422):
        raise BotMediaError("Telegram не принял файл", status_code=422)
    if response.status_code >= 400:
        raise BotMediaError(f"медиа-сервер бота вернул {response.status_code}")
    body = response.json() or {}
    if not body.get("file_id"):
        raise BotMediaError("медиа-сервер бота не вернул file_id")
    return body


async def upload_photo(data: bytes, filename: str, content_type: str) -> str:
    return (await upload_file(data, filename, content_type))["file_id"]
