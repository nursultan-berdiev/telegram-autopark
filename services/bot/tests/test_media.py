"""Медиа-сервер бота: авторизация, тип по сигнатуре, карта ошибок Telegram."""
from __future__ import annotations

import io
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

from aiogram.exceptions import (
    TelegramBadRequest,
    TelegramNetworkError,
    TelegramNotFound,
)
from aiohttp.test_utils import TestClient, TestServer

from app.config import settings
from app.media import build_media_app

JPEG = b"\xff\xd8\xff\xe0\x00\x10JFIF\x00data"


def _bot(file_path: str = "photos/file_0", data: bytes = JPEG) -> MagicMock:
    bot = MagicMock()
    bot.get_file = AsyncMock(return_value=SimpleNamespace(file_path=file_path))
    bot.download_file = AsyncMock(return_value=io.BytesIO(data))
    return bot


async def _get(bot, token="secret", header="Bearer secret"):
    headers = {"Authorization": header} if header is not None else {}
    async with TestClient(TestServer(build_media_app(bot))) as client:
        return await client.get("/media/FID", headers=headers)


async def test_without_bearer_401(monkeypatch):
    monkeypatch.setattr(settings, "core_api_token", "secret")
    resp = await _get(_bot(), header=None)
    assert resp.status == 401


async def test_wrong_token_401(monkeypatch):
    monkeypatch.setattr(settings, "core_api_token", "secret")
    resp = await _get(_bot(), header="Bearer nope")
    assert resp.status == 401


async def test_disabled_when_no_token_503(monkeypatch):
    monkeypatch.setattr(settings, "core_api_token", "")
    resp = await _get(_bot(), header="Bearer ")
    assert resp.status == 503


async def test_returns_bytes_type_and_nosniff(monkeypatch):
    monkeypatch.setattr(settings, "core_api_token", "secret")
    bot = _bot(data=JPEG)
    async with TestClient(TestServer(build_media_app(bot))) as client:
        resp = await client.get("/media/FID", headers={"Authorization": "Bearer secret"})
        assert resp.status == 200
        assert resp.headers["Content-Type"] == "image/jpeg"
        assert resp.headers["X-Content-Type-Options"] == "nosniff"
        assert await resp.read() == JPEG
    bot.get_file.assert_awaited_once_with("FID")


async def test_sniffs_pdf(monkeypatch):
    monkeypatch.setattr(settings, "core_api_token", "secret")
    resp = await _get(_bot(data=b"%PDF-1.7 ..."))
    assert resp.status == 200
    assert resp.headers["Content-Type"] == "application/pdf"


async def test_html_content_served_as_octet_stream(monkeypatch):
    """Расширение из Telegram не влияет: HTML-байты уходят как octet-stream."""
    monkeypatch.setattr(settings, "core_api_token", "secret")
    resp = await _get(_bot(file_path="docs/x.html", data=b"<html><script>evil</script>"))
    assert resp.status == 200
    assert resp.headers["Content-Type"] == "application/octet-stream"


async def test_empty_file_path_404(monkeypatch):
    monkeypatch.setattr(settings, "core_api_token", "secret")
    resp = await _get(_bot(file_path=None))
    assert resp.status == 404


async def test_telegram_not_found_404(monkeypatch):
    monkeypatch.setattr(settings, "core_api_token", "secret")
    bot = _bot()
    bot.get_file = AsyncMock(side_effect=TelegramNotFound(method=None, message="no file"))
    assert (await _get(bot)).status == 404


async def test_telegram_bad_request_404(monkeypatch):
    monkeypatch.setattr(settings, "core_api_token", "secret")
    bot = _bot()
    bot.get_file = AsyncMock(side_effect=TelegramBadRequest(method=None, message="file is too big"))
    assert (await _get(bot)).status == 404


async def test_telegram_network_error_502(monkeypatch):
    """Временный сбой Telegram — не выдаём за «файла нет»."""
    monkeypatch.setattr(settings, "core_api_token", "secret")
    bot = _bot()
    bot.get_file = AsyncMock(side_effect=TelegramNetworkError(method=None, message="timeout"))
    assert (await _get(bot)).status == 502


async def test_unexpected_error_500(monkeypatch):
    monkeypatch.setattr(settings, "core_api_token", "secret")
    bot = _bot()
    bot.get_file = AsyncMock(side_effect=RuntimeError("boom"))
    assert (await _get(bot)).status == 500


# --- загрузка фото из веб-админки ------------------------------------------


def _upload_bot(file_id: str = "NEWFID") -> MagicMock:
    bot = MagicMock()
    bot.send_photo = AsyncMock(
        return_value=SimpleNamespace(
            message_id=77, photo=[SimpleNamespace(file_id="small", file_size=10), SimpleNamespace(file_id=file_id, file_size=999)]
        )
    )
    bot.send_document = AsyncMock(
        return_value=SimpleNamespace(message_id=78, document=SimpleNamespace(file_id="DOCFID", file_name="osago.pdf", file_size=1234))
    )
    bot.delete_message = AsyncMock()
    return bot


async def _upload(bot, data: bytes = JPEG, header="Bearer secret", as_=None, filename="car.jpg"):
    from aiohttp import FormData

    form = FormData()
    form.add_field("file", data, filename=filename, content_type="application/octet-stream")
    if as_:
        form.add_field("as", as_)
    async with TestClient(TestServer(build_media_app(bot))) as client:
        resp = await client.post("/upload", data=form, headers={"Authorization": header})
        body = await resp.json() if resp.status == 200 else None
        return resp.status, body


async def test_upload_returns_largest_file_id_and_deletes_message(monkeypatch):
    monkeypatch.setattr(settings, "core_api_token", "secret")
    monkeypatch.setattr(settings, "admin_ids", [555])
    monkeypatch.setattr(settings, "media_upload_chat_id", None)
    bot = _upload_bot()
    status, body = await _upload(bot)
    assert (status, body["file_id"], body["file_kind"]) == (200, "NEWFID", "photo")
    chat, _photo = bot.send_photo.await_args.args
    assert chat == 555 and bot.send_photo.await_args.kwargs["disable_notification"] is True
    bot.delete_message.assert_awaited_once_with(555, 77)


async def test_upload_uses_configured_chat(monkeypatch):
    monkeypatch.setattr(settings, "core_api_token", "secret")
    monkeypatch.setattr(settings, "media_upload_chat_id", -100500)
    bot = _upload_bot()
    status, _ = await _upload(bot)
    assert status == 200 and bot.send_photo.await_args.args[0] == -100500


async def test_upload_rejects_non_image_and_needs_token(monkeypatch):
    monkeypatch.setattr(settings, "core_api_token", "secret")
    monkeypatch.setattr(settings, "admin_ids", [555])
    bot = _upload_bot()
    assert (await _upload(bot, data=b"<html>x</html>"))[0] == 415
    assert (await _upload(bot, header="Bearer nope"))[0] == 401
    bot.send_photo.assert_not_awaited()


async def test_upload_survives_failed_delete(monkeypatch):
    monkeypatch.setattr(settings, "core_api_token", "secret")
    monkeypatch.setattr(settings, "admin_ids", [555])
    bot = _upload_bot()
    bot.delete_message = AsyncMock(side_effect=TelegramBadRequest(method=MagicMock(), message="message can't be deleted"))
    status, body = await _upload(bot)
    assert (status, body["file_id"]) == (200, "NEWFID")


async def test_upload_as_document_keeps_file(monkeypatch):
    monkeypatch.setattr(settings, "core_api_token", "secret")
    monkeypatch.setattr(settings, "admin_ids", [555])
    monkeypatch.setattr(settings, "media_upload_chat_id", None)
    bot = _upload_bot()
    status, body = await _upload(bot, data=b"%PDF-1.7 osago", as_="document", filename="osago.pdf")
    assert status == 200
    assert body == {"file_id": "DOCFID", "file_kind": "document", "file_name": "osago.pdf", "file_size": 1234}
    bot.send_photo.assert_not_awaited()
    bot.delete_message.assert_awaited_once_with(555, 78)
