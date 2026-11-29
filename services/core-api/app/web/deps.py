"""Зависимости админки: кто вошёл и пускать ли его."""
from __future__ import annotations

from fastapi import Cookie, Depends, HTTPException, Request, status
from fastapi.responses import RedirectResponse

from app import audit
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.db.session import get_session
from app.domain.access import get_access
from app.web.session import admin_from_cookie


class NotLoggedIn(HTTPException):
    """Отдельный тип: на страницах это редирект, а не голый 401."""

    def __init__(self) -> None:
        super().__init__(status_code=status.HTTP_401_UNAUTHORIZED, detail="нужен вход")


async def current_admin(
    request: Request,
    autopark_admin: str | None = Cookie(default=None),
    session: AsyncSession = Depends(get_session),
) -> int:
    """Админ веб-страниц по куке. Права проверяются на каждом запросе (а не
    только при входе): доступ могли отозвать после выдачи куки, подпись
    при этом осталась бы валидной. Выключенная админка — явный 404 (vs «не вошёл»)."""
    if not settings.admin_web_enabled:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="админка не настроена"
        )
    tg = await admin_from_cookie(autopark_admin, session)
    if tg is None:
        raise NotLoggedIn()
    audit.mark(request.scope, tg, audit.SOURCE_WEB)
    return tg


def login_redirect() -> RedirectResponse:
    return RedirectResponse(url="/admin/login-required", status_code=303)


async def current_settings_admin(
    tg: int = Depends(current_admin), session: AsyncSession = Depends(get_session)
) -> int:
    """Старые HTML-формы расписаний: та же правка автоматизаций, что и в SPA, —
    нужно право «Настройки», иначе формы стали бы обходом прав."""
    access = await get_access(session, tg)
    if access is None or not access.can("settings"):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="нет права «Настройки»")
    return tg
