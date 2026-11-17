"""Внутренний HTTP-сервер бота: байты файла по Telegram file_id.

Фото машин, селфи водителей, документы и фотоконтроль хранятся как Telegram
file_id — байтов нет ни в core-api, ни на диске. Скачать их может только тот,
у кого токен бота, поэтому веб-админка (core-api) ходит за ними сюда. Порт
наружу не публикуется; доступ закрыт общим CORE_API_TOKEN (тем же, что бот шлёт
в core-api), чтобы в одной docker-сети к файлам не дотянулся посторонний.
"""
from __future__ import annotations

import hmac
import logging

from aiogram import Bot
from aiogram.exceptions import (
    TelegramAPIError,
    TelegramBadRequest,
    TelegramEntityTooLarge,
    TelegramNetworkError,
    TelegramNotFound,
    TelegramRetryAfter,
    TelegramServerError,
)
from aiogram.types import BufferedInputFile
from aiohttp import web

from app.config import settings

logger = logging.getLogger(__name__)

# Типизированный ключ вместо строки: aiohttp 3.9+ иначе шлёт NotAppKeyWarning.
_BOT_KEY: web.AppKey[Bot] = web.AppKey("bot", Bot)

# Тип определяем ТОЛЬКО по сигнатуре содержимого, а не по пути файла в Telegram:
# у документов getFile сохраняет исходное расширение, и mimetypes отдал бы
# text/html / image/svg+xml — с origin core-api (где кука админа) это хранимый
# XSS. Неопознанное → octet-stream. core-api дополнительно фильтрует по белому
# списку (защита в два слоя).
_MAGIC: tuple[tuple[bytes, str], ...] = (
    (b"\xff\xd8\xff", "image/jpeg"),
    (b"\x89PNG\r\n\x1a\n", "image/png"),
    (b"%PDF", "application/pdf"),
    (b"GIF87a", "image/gif"),
    (b"GIF89a", "image/gif"),
)

_NOSNIFF = {"X-Content-Type-Options": "nosniff"}


def _content_type(data: bytes) -> str:
    for magic, ctype in _MAGIC:
        if data.startswith(magic):
            return ctype
    return "application/octet-stream"


# Фото из веб-админки: тот же предел, что у sendPhoto в Telegram.
MAX_UPLOAD_BYTES = 10 * 1024 * 1024
_PHOTO_TYPES = {"image/jpeg", "image/png", "image/webp"}


def _authorize(request: web.Request) -> None:
    expected = settings.core_api_token
    if not expected:
        # Без общего токена эндпойнт открыт всем в сети — безопаснее не отдавать.
        raise web.HTTPServiceUnavailable(reason="CORE_API_TOKEN не задан")
    provided = request.headers.get("Authorization", "")
    if not hmac.compare_digest(provided, f"Bearer {expected}"):
        raise web.HTTPUnauthorized()


def _photo_type(data: bytes) -> str:
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    return _content_type(data)


async def _media(request: web.Request) -> web.Response:
    _authorize(request)
    file_id = request.match_info["file_id"]
    bot = request.app[_BOT_KEY]
    try:
        tg_file = await bot.get_file(file_id)
        if not tg_file.file_path:
            raise web.HTTPNotFound()
        buffer = await bot.download_file(tg_file.file_path)
    except (TelegramNotFound, TelegramBadRequest, TelegramEntityTooLarge) as exc:
        # нет файла / неверный file_id / больше 20 МБ — для админки это «нет файла»
        logger.info("медиа %s недоступен: %s", file_id, exc)
        raise web.HTTPNotFound() from exc
    except (TelegramRetryAfter, TelegramNetworkError, TelegramServerError) as exc:
        # временный сбой Telegram — пусть клиент повторит, а не считает файл утраченным
        logger.warning("медиа %s: временный сбой Telegram: %s", file_id, exc)
        raise web.HTTPBadGateway() from exc
    except web.HTTPException:
        raise
    except Exception:
        logger.exception("медиа %s: неожиданная ошибка", file_id)
        raise web.HTTPInternalServerError() from None

    data = buffer.read()
    return web.Response(body=data, content_type=_content_type(data), headers=_NOSNIFF)


async def _upload(request: web.Request) -> web.Response:
    """Фото из веб-админки → Telegram file_id, как у фото, присланного боту.

    Своего хранилища нет: все фото машин и селфи живут в Telegram. Получить
    file_id можно только отправив файл, поэтому бот шлёт его без звука в
    служебный чат и сразу удаляет сообщение — file_id остаётся рабочим.
    """
    _authorize(request)
    chat_id = settings.media_upload_chat_id or (settings.admin_ids[0] if settings.admin_ids else None)
    if chat_id is None:
        raise web.HTTPServiceUnavailable(reason="не задан чат для загрузки фото")
    form = await request.post()
    field = form.get("file")
    if not isinstance(field, web.FileField):
        raise web.HTTPBadRequest(reason="нет файла")
    data = field.file.read()
    if _photo_type(data) not in _PHOTO_TYPES:
        raise web.HTTPUnsupportedMediaType(reason="нужна картинка JPEG, PNG или WebP")

    bot = request.app[_BOT_KEY]
    try:
        message = await bot.send_photo(
            chat_id,
            BufferedInputFile(data, filename=field.filename or "photo.jpg"),
            disable_notification=True,
        )
    except (TelegramRetryAfter, TelegramNetworkError, TelegramServerError) as exc:
        logger.warning("загрузка фото: временный сбой Telegram: %s", exc)
        raise web.HTTPBadGateway() from exc
    except TelegramAPIError as exc:
        logger.warning("загрузка фото: Telegram отказал: %s", exc)
        raise web.HTTPUnprocessableEntity(reason="Telegram не принял фото") from exc
    try:
        await bot.delete_message(chat_id, message.message_id)
    except TelegramAPIError as exc:
        # file_id уже получен; неудалённое сообщение — мелочь, но пусть будет в логе.
        logger.info("загрузка фото: не удалось удалить служебное сообщение: %s", exc)
    return web.json_response({"file_id": message.photo[-1].file_id})


def build_media_app(bot: Bot) -> web.Application:
    # Запас сверх 10 МБ — на обёртку multipart.
    app = web.Application(client_max_size=MAX_UPLOAD_BYTES + 512 * 1024)
    app[_BOT_KEY] = bot
    app.router.add_get("/media/{file_id}", _media)
    app.router.add_post("/upload", _upload)
    return app


async def start_media_server(bot: Bot) -> web.AppRunner:
    """Поднимает медиа-сервер рядом с long-polling. Возвращает runner для
    остановки в finally. При занятом порте чистит runner и пробрасывает OSError —
    решение, падать или продолжать без медиа, принимает вызывающий."""
    runner = web.AppRunner(build_media_app(bot))
    await runner.setup()
    site = web.TCPSite(runner, host=settings.media_host, port=settings.media_port)
    try:
        await site.start()
    except OSError:
        await runner.cleanup()
        raise
    logger.info("Медиа-сервер бота слушает %s:%d", settings.media_host, settings.media_port)
    return runner
