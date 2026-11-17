"""Фото паспорта и водительского удостоверения: при регистрации и из меню водителя.

Распознаёт фото core-api в фоне, бот результата не ждёт: только отдаёт file_id.
"""
from __future__ import annotations

from aiogram import F, Router
from aiogram.filters import StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State
from aiogram.types import Message, ReplyKeyboardMarkup
from aiogram.utils.keyboard import ReplyKeyboardBuilder

from app.client import ApiClient, ApiError
from app.filters import IsDriver
from app.keyboards.driver_menu import BTN_MY_DOCS, driver_menu
from app.states.driver_documents import DriverDocuments as S

router = Router(name="driver_documents")

BTN_SKIP = "Пропустить"
BTN_CANCEL = "Отмена"

# Порядок шагов: состояние, kind для core-api, подпись в итоге, подсказка.
STEPS: list[tuple[State, str, str, str]] = [
    (S.passport_front, "passport_front", "Паспорт, лицевая сторона",
     "Паспорт (ID-карта) — лицевая сторона, целиком, без бликов."),
    (S.passport_back, "passport_back", "Паспорт, оборотная сторона",
     "Паспорт — оборотная сторона (там ПИН и кем выдан)."),
    (S.license_front, "license_front", "Права, лицевая сторона",
     "Водительское удостоверение — лицевая сторона."),
    (S.license_back, "license_back", "Права, оборотная сторона",
     "Водительское удостоверение — оборотная сторона."),
]
_INDEX = {step[0].state: i for i, step in enumerate(STEPS)}
_IMAGE_MIMES = {"image/jpeg", "image/png"}


def _step_kb() -> ReplyKeyboardMarkup:
    builder = ReplyKeyboardBuilder()
    builder.button(text=BTN_SKIP)
    builder.button(text=BTN_CANCEL)
    builder.adjust(2)
    return builder.as_markup(resize_keyboard=True)


async def _ask(message: Message, state: FSMContext, index: int) -> None:
    step_state, _, _, hint = STEPS[index]
    await state.set_state(step_state)
    await message.answer(
        f"Фото {index + 1} из {len(STEPS)}. {hint}", reply_markup=_step_kb()
    )


async def start_documents(message: Message, state: FSMContext, intro: str) -> None:
    await state.clear()
    await message.answer(intro)
    await _ask(message, state, 0)


async def _finish(
    message: Message, state: FSMContext, api: ApiClient, tg_id: int
) -> None:
    data = await state.get_data()
    have = set(data.get("sent") or [])
    try:
        docs = await api.my_documents(tg_id) or []
        have |= {d["kind"] for d in docs}
    except ApiError:
        pass  # итог по тому, что отправили в этой сессии
    await state.clear()
    lines = [
        f"{'✅' if kind in have else '—'} {title}" for _, kind, title, _ in STEPS
    ]
    await message.answer(
        "Готово. Что у нас есть:\n"
        + "\n".join(lines)
        + "\n\nДанные с фото проверит администратор.",
        reply_markup=driver_menu(),
    )


async def _next(
    message: Message, state: FSMContext, api: ApiClient, tg_id: int
) -> None:
    current = _INDEX[await state.get_state()]
    if current + 1 < len(STEPS):
        await _ask(message, state, current + 1)
    else:
        await _finish(message, state, api, tg_id)


@router.message(F.text == BTN_MY_DOCS, IsDriver)
async def my_documents(
    message: Message, state: FSMContext, api: ApiClient
) -> None:
    try:
        docs = await api.my_documents(message.from_user.id) or []
    except ApiError as exc:
        await message.answer(exc.human)
        return
    have = {d["kind"] for d in docs}
    lines = [
        f"{'✅' if kind in have else '—'} {title}" for _, kind, title, _ in STEPS
    ]
    await start_documents(
        message,
        state,
        intro="Ваши документы:\n"
        + "\n".join(lines)
        + "\n\nПрисланное фото заменит прежнее. Пропустите сторону, "
        "если менять её не нужно.",
    )


@router.message(StateFilter(S), F.text == BTN_CANCEL)
async def cancel(message: Message, state: FSMContext) -> None:
    await state.clear()
    await message.answer("Хорошо, вернёмся к документам позже.", reply_markup=driver_menu())


@router.message(StateFilter(S), F.text == BTN_SKIP)
async def skip(message: Message, state: FSMContext, api: ApiClient) -> None:
    await _next(message, state, api, message.from_user.id)


async def _submit(
    message: Message,
    state: FSMContext,
    api: ApiClient,
    file_id: str,
    file_kind: str,
) -> None:
    kind = STEPS[_INDEX[await state.get_state()]][1]
    tg_id = message.from_user.id
    try:
        await api.add_my_document(tg_id, kind, file_id, file_kind)
    except ApiError as exc:
        await message.answer(exc.human)
        return
    data = await state.get_data()
    await state.update_data(sent=[*(data.get("sent") or []), kind])
    await _next(message, state, api, tg_id)


@router.message(StateFilter(S), F.photo)
async def got_photo(message: Message, state: FSMContext, api: ApiClient) -> None:
    await _submit(message, state, api, message.photo[-1].file_id, "photo")


@router.message(StateFilter(S), F.document)
async def got_document(message: Message, state: FSMContext, api: ApiClient) -> None:
    if (message.document.mime_type or "") not in _IMAGE_MIMES:
        await message.answer("Нужна фотография документа (JPG или PNG). Пришлите фото.")
        return
    await _submit(message, state, api, message.document.file_id, "document")


@router.message(StateFilter(S))
async def not_a_photo(message: Message) -> None:
    await message.answer(
        "Жду фото документа. Пришлите снимок или нажмите «Пропустить»."
    )
