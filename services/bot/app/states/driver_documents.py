"""FSM сбора фото документов водителя: по одному шагу на сторону."""
from __future__ import annotations

from aiogram.fsm.state import State, StatesGroup


class DriverDocuments(StatesGroup):
    passport_front = State()
    passport_back = State()
    license_front = State()
    license_back = State()
