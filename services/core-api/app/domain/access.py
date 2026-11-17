"""Права в админке: кто может войти и что может менять.

Владельцы — ADMIN_IDS из окружения: все права плюс управление доступом, через
интерфейс их не изменить. Остальные — строки admin_users: запись даёт просмотр,
правка выдаётся по разделам. Общего права «редактирование» нет — так решил
владелец, — и блокировка двигателя тоже отдельный раздел.

Проверка одна на всех: веб-сессия, бот и импорт штрафов приходят сюда же.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.db.models import AdminUser
from app.errors import Conflict, DomainError, NotFound

# Ключ раздела → подпись для интерфейса и отказов. Порядок — как в меню.
SECTIONS: dict[str, str] = {
    "cars": "Машины",
    "drivers": "Водители",
    "payments": "Оплаты и графики",
    "fines": "Штрафы",
    "engine": "Блокировка двигателя",
    "announcements": "Объявления",
    "settings": "Настройки",
    "map": "Карта Traccar",
}

SECTION_HINTS: dict[str, str] = {
    "cars": "добавить, изменить и удалить машину, трекер, ТО, документы машины",
    "drivers": "пригласить, изменить данные и фото документов, уволить",
    "payments": "график оплат, правка оплаты по чеку, «Пересчитать»",
    "fines": "добавить, изменить, отметить оплаченным, удалить, проверить сейчас",
    "engine": "стоп, пуск и взвод блокировки двигателя",
    "announcements": "отправить и удалить объявление водителям",
    "settings": "автоматизации, общие документы, правила алертов",
    "map": "вход в Traccar — там тоже можно слать команды трекеру",
}


@dataclass(frozen=True)
class Access:
    tg_user_id: int
    name: str | None
    is_owner: bool
    permissions: frozenset[str]

    def can(self, section: str) -> bool:
        return self.is_owner or section in self.permissions

    def granted(self) -> list[str]:
        return [key for key in SECTIONS if self.can(key)]


def _clean(permissions: object) -> list[str]:
    items = permissions if isinstance(permissions, list) else []
    return [key for key in SECTIONS if key in items]


async def get_access(session: AsyncSession, tg_user_id: int | None) -> Access | None:
    """None — входа в админку нет."""
    if tg_user_id is None:
        return None
    row = await session.get(AdminUser, tg_user_id)
    if settings.is_admin(tg_user_id):
        return Access(tg_user_id, row.name if row else None, True, frozenset(SECTIONS))
    if row is None or not row.active:
        return None
    return Access(tg_user_id, row.name, False, frozenset(_clean(row.permissions)))


# --- управление доступом (только владелец) -----------------------------------


@dataclass(frozen=True)
class UserRow:
    tg_user_id: int
    name: str | None
    is_owner: bool
    active: bool
    permissions: list[str]
    created_at: datetime | None
    updated_at: datetime | None


async def list_users(session: AsyncSession) -> list[UserRow]:
    rows = {r.tg_user_id: r for r in await session.scalars(select(AdminUser))}
    out = [
        UserRow(tg, rows[tg].name if tg in rows else None, True, True, list(SECTIONS),
                rows[tg].created_at if tg in rows else None, rows[tg].updated_at if tg in rows else None)
        for tg in settings.admin_ids
    ]
    for r in sorted(rows.values(), key=lambda r: (r.name or "", r.tg_user_id)):
        if r.tg_user_id in settings.admin_ids:
            continue
        out.append(UserRow(r.tg_user_id, r.name, False, r.active, _clean(r.permissions), r.created_at, r.updated_at))
    return out


async def save_user(
    session: AsyncSession,
    *,
    tg_user_id: int,
    name: str | None,
    permissions: list[str],
    active: bool,
    actor: int,
    create: bool,
) -> AdminUser:
    """Завести (create=True) или обновить пользователя. Владельцу — только имя."""
    if tg_user_id <= 0:
        raise DomainError("Telegram ID — положительное число", status_code=422)
    unknown = [p for p in permissions if p not in SECTIONS]
    if unknown:
        raise DomainError(f"неизвестные разделы: {', '.join(unknown)}", status_code=422)
    row = await session.get(AdminUser, tg_user_id)
    if create and row is not None:
        raise Conflict("такой пользователь уже есть")
    if not create and row is None and not settings.is_admin(tg_user_id):
        raise NotFound("пользователь не найден")
    if row is None:
        row = AdminUser(tg_user_id=tg_user_id, created_by=actor, permissions=[])
        session.add(row)
    row.name = (name or "").strip()[:128] or None
    if settings.is_admin(tg_user_id):
        # Владелец всегда со всеми правами: менять ему можно только подпись.
        row.permissions = []
        row.active = True
    else:
        row.permissions = _clean(permissions)
        row.active = active
    row.updated_at = datetime.now(timezone.utc)
    await session.commit()
    await session.refresh(row)
    return row


async def delete_user(session: AsyncSession, tg_user_id: int) -> None:
    if settings.is_admin(tg_user_id):
        raise Conflict("владельца из ADMIN_IDS удалить нельзя — он задаётся в настройках сервера")
    row = await session.get(AdminUser, tg_user_id)
    if row is None:
        raise NotFound("пользователь не найден")
    await session.delete(row)
    await session.commit()
