"""Управление доступом к админке — только владелец (ADMIN_IDS).

Изменения прав видны в журнале действий: аудит пишет, кто и кому менял доступ.
"""
from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import require_owner
from app.db.session import get_session
from app.domain import access as access_domain
from contracts import AccessSectionDTO, AdminUserDTO, AdminUsersDTO, AdminUserSave

router = APIRouter()


def _utc(dt: datetime | None) -> datetime | None:
    if dt is not None and dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


async def _listing(session: AsyncSession) -> AdminUsersDTO:
    users = await access_domain.list_users(session)
    return AdminUsersDTO(
        sections=[
            AccessSectionDTO(key=k, label=v, hint=access_domain.SECTION_HINTS[k])
            for k, v in access_domain.SECTIONS.items()
        ],
        users=[
            AdminUserDTO(
                tg_user_id=u.tg_user_id, name=u.name, is_owner=u.is_owner, active=u.active,
                permissions=u.permissions, created_at=_utc(u.created_at), updated_at=_utc(u.updated_at),
            )
            for u in users
        ],
    )


@router.get("/admin-users", response_model=AdminUsersDTO)
async def list_admin_users(
    session: AsyncSession = Depends(get_session), _: int = Depends(require_owner)
) -> AdminUsersDTO:
    return await _listing(session)


@router.post("/admin-users", response_model=AdminUsersDTO, status_code=201)
async def add_admin_user(
    payload: AdminUserSave,
    session: AsyncSession = Depends(get_session),
    actor: int = Depends(require_owner),
) -> AdminUsersDTO:
    await access_domain.save_user(
        session, tg_user_id=payload.tg_user_id, name=payload.name,
        permissions=payload.permissions, active=payload.active, actor=actor, create=True,
    )
    return await _listing(session)


@router.put("/admin-users/{tg_user_id}", response_model=AdminUsersDTO)
async def update_admin_user(
    tg_user_id: int,
    payload: AdminUserSave,
    session: AsyncSession = Depends(get_session),
    actor: int = Depends(require_owner),
) -> AdminUsersDTO:
    await access_domain.save_user(
        session, tg_user_id=tg_user_id, name=payload.name,
        permissions=payload.permissions, active=payload.active, actor=actor, create=False,
    )
    return await _listing(session)


@router.delete("/admin-users/{tg_user_id}", response_model=AdminUsersDTO)
async def delete_admin_user(
    tg_user_id: int,
    session: AsyncSession = Depends(get_session),
    _: int = Depends(require_owner),
) -> AdminUsersDTO:
    await access_domain.delete_user(session, tg_user_id)
    return await _listing(session)
