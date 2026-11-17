"""Сбор фото паспорта и прав: поток из 4 шагов, пропуск, отказ не-картинкам, регистрация."""
from __future__ import annotations

from datetime import datetime, timezone

from aiogram import Bot
from aiogram.fsm.context import FSMContext
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.fsm.storage.base import StorageKey
from aiogram.types import Chat, Document, Message, PhotoSize, User

from app.client import ApiError
from app.handlers import driver_documents as h
from app.handlers import registration as reg
from app.states.driver_documents import DriverDocuments as S
from app.states.registration import Registration
from tests.conftest import DRIVER_ID, FakeApi
from tests.test_receipt_input import FakeSession


def _bot() -> Bot:
    return Bot(token="123:TEST", session=FakeSession())


def _state() -> FSMContext:
    return FSMContext(
        storage=MemoryStorage(),
        key=StorageKey(bot_id=1, chat_id=DRIVER_ID, user_id=DRIVER_ID),
    )


def _msg(bot: Bot, **kwargs) -> Message:
    return Message(
        message_id=1,
        date=datetime.now(timezone.utc),
        chat=Chat(id=DRIVER_ID, type="private"),
        from_user=User(id=DRIVER_ID, is_bot=False, first_name="В"),
        **kwargs,
    ).as_(bot)


def _photo(bot: Bot, fid: str) -> Message:
    return _msg(bot, photo=[
        PhotoSize(file_id=fid + "-s", file_unique_id="a", width=1, height=1),
        PhotoSize(file_id=fid, file_unique_id="b", width=9, height=9),
    ])


def _texts(bot: Bot) -> list[str]:
    return [c.text for c in bot.session.calls if hasattr(c, "text") and c.text]


async def _start(bot, state, api):
    await h.start_documents(_msg(bot, text="x"), state, intro="Привет")


async def test_full_flow_sends_four_documents(driver_api: FakeApi):
    bot, state = _bot(), _state()
    await _start(bot, state, driver_api)
    assert await state.get_state() == S.passport_front.state
    for i, kind in enumerate(["passport_front", "passport_back", "license_front", "license_back"]):
        await h.got_photo(_photo(bot, f"f{i}"), state, driver_api)
    calls = driver_api.called("add_my_document")
    assert [c[0][1] for c in calls] == [
        "passport_front", "passport_back", "license_front", "license_back"
    ]
    assert calls[0][0] == (DRIVER_ID, "passport_front", "f0", "photo")
    assert await state.get_state() is None
    assert "Данные с фото проверит администратор" in _texts(bot)[-1]
    assert _texts(bot)[-1].count("✅") == 4


async def test_skip_moves_on_without_api_call(driver_api: FakeApi):
    bot, state = _bot(), _state()
    driver_api.set("my_documents", [{"kind": "passport_front"}])
    await _start(bot, state, driver_api)
    await h.skip(_msg(bot, text="Пропустить"), state, driver_api)
    assert await state.get_state() == S.passport_back.state
    assert not driver_api.called("add_my_document")
    for _ in range(3):
        await h.skip(_msg(bot, text="Пропустить"), state, driver_api)
    last = _texts(bot)[-1]
    assert await state.get_state() is None
    assert last.count("✅") == 1 and last.count("—") == 3


async def test_non_image_document_rejected(driver_api: FakeApi):
    bot, state = _bot(), _state()
    await _start(bot, state, driver_api)
    pdf = _msg(bot, document=Document(file_id="d", file_unique_id="u", mime_type="application/pdf"))
    await h.got_document(pdf, state, driver_api)
    assert not driver_api.called("add_my_document")
    assert await state.get_state() == S.passport_front.state
    png = _msg(bot, document=Document(file_id="d2", file_unique_id="u", mime_type="image/png"))
    await h.got_document(png, state, driver_api)
    assert driver_api.called("add_my_document")[0][0][3] == "document"


async def test_api_error_keeps_step(driver_api: FakeApi):
    def boom(*a, **k):
        raise ApiError(403, "Нет доступа")

    driver_api.set("add_my_document", boom)
    bot, state = _bot(), _state()
    await _start(bot, state, driver_api)
    await h.got_photo(_photo(bot, "f"), state, driver_api)
    assert await state.get_state() == S.passport_front.state


async def test_my_documents_button_shows_status_and_starts_flow(driver_api: FakeApi):
    driver_api.set("my_documents", [{"kind": "license_front", "status": "done"}])
    bot, state = _bot(), _state()
    await h.my_documents(_msg(bot, text="🪪 Мои документы"), state, driver_api)
    first = _texts(bot)[0]
    assert "✅ Права, лицевая сторона" in first and "— Паспорт, лицевая сторона" in first
    assert await state.get_state() == S.passport_front.state


async def test_registration_selfie_continues_to_documents(driver_api: FakeApi):
    class MW:
        def invalidate(self, uid): pass

    driver_api.set("resolve_invitation", {"ok": True, "car_plate": "01KG001AAA"})
    driver_api.set("register_driver", {"full_name": "Иванов Иван"})
    bot, state = _bot(), _state()
    await state.set_state(Registration.selfie)
    await state.update_data(invite_code="c", full_name="Иванов Иван", phone="+996555", inn="12345678")
    await reg.reg_selfie(_photo(bot, "self"), state, driver_api, MW(), bot)
    assert await state.get_state() == S.passport_front.state
    texts = _texts(bot)
    assert any("Регистрация завершена" in t for t in texts)
    assert any("Шаг 5 из 5" in t for t in texts)
