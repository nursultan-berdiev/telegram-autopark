"""Фильтры доступа по роли (используют data["role"] из RoleMiddleware)."""
from __future__ import annotations

from aiogram.filters import BaseFilter
from aiogram.types import TelegramObject

from app.middlewares.role import Role


class RoleFilter(BaseFilter):
    def __init__(self, *roles: Role) -> None:
        self.roles = roles

    async def __call__(self, event: TelegramObject, role: Role) -> bool:
        return role in self.roles


IsAdmin = RoleFilter(Role.admin)
IsDriver = RoleFilter(Role.driver)
IsGuest = RoleFilter(Role.guest)
# Экраны, куда ходят обе роли, но с разной областью видимости: гость должен
# отсекаться фильтром, а не проверкой внутри хендлера — забыть её слишком легко.
IsAdminOrDriver = RoleFilter(Role.admin, Role.driver)


class HasPerm(BaseFilter):
    """Админ с правом на правку в разделе (cars, drivers, payments, fines, engine…).

    Сервер всё равно проверит право сам и ответит 403 — фильтр лишь не даёт
    начинать сценарий, который в конце упрётся в отказ.
    """

    def __init__(self, section: str) -> None:
        self.section = section

    async def __call__(self, event: TelegramObject, role: Role, perms: frozenset[str] = frozenset()) -> bool:
        return role is Role.admin and self.section in perms
