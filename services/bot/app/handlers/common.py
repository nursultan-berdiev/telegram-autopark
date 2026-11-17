"""Общие команды: отмена текущего сценария."""
from __future__ import annotations

from aiogram import Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import Message

from app.keyboards.admin import admin_menu
from app.keyboards.driver_menu import driver_menu
from app.middlewares.role import Role

router = Router(name="common")


@router.message(Command("cancel"))
async def cancel(message: Message, state: FSMContext, role: Role) -> None:
    current = await state.get_state()
    await state.clear()
    if current is None:
        await message.answer("Нечего отменять.")
        return
    markup = None
    if role is Role.admin:
        markup = admin_menu()
    elif role is Role.driver:
        # Иначе после отмены сценария документов у водителя осталась бы его клавиатура.
        markup = driver_menu()
    await message.answer("Действие отменено.", reply_markup=markup)
