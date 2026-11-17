"""Фото документов водителя: из бота (водитель сам) и из веб-админки.

После сохранения фото распознаётся в фоне (app.domain.driver_documents.recognize):
ответ уходит сразу со статусом pending, админка перечитывает список, пока
распознавание не закончится.
"""
from __future__ import annotations

from fastapi import APIRouter, BackgroundTasks, Depends, Response, UploadFile
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import require_core, require_perm, tg_user_id
from app.db.models import DriverDocument
from app.db.session import get_session
from app.domain import driver_documents as docs
from app.domain import drivers as drivers_service
from app.errors import DomainError, NotFound
from app.routers._dto import file_rev, utc
from app.routers.media import store_photo
from contracts import DRIVER_DOC_KINDS, DriverDocumentDTO, DriverDocumentSubmit

router = APIRouter()


def _dto(doc: DriverDocument) -> DriverDocumentDTO:
    return DriverDocumentDTO(
        id=doc.id,
        driver_id=doc.driver_id,
        kind=doc.kind,
        file_rev=file_rev(doc.file_id),
        status=doc.status,
        recognized=doc.recognized,
        error=doc.error,
        recognized_at=utc(doc.recognized_at),
        source=doc.source,
        uploaded_by=doc.uploaded_by,
        created_at=utc(doc.created_at),
        updated_at=utc(doc.updated_at),
    )


def _kind(kind: str) -> str:
    if kind not in DRIVER_DOC_KINDS:
        raise DomainError(f"неизвестный вид документа: {kind}", status_code=422)
    return kind


async def _active_driver_by_tg(session: AsyncSession, actor: int | None):
    driver = await drivers_service.get_driver_by_tg(session, actor) if actor else None
    if driver is None or not driver.active:
        raise DomainError("фото документов присылает работающий водитель", status_code=403)
    return driver


async def _driver_or_404(session: AsyncSession, driver_id: int):
    driver = await drivers_service.get_driver(session, driver_id)
    if driver is None:
        raise NotFound(f"водитель {driver_id} не найден")
    return driver


# /me — выше /{driver_id}: иначе «me» разбирался бы как id.
@router.get("/drivers/me/documents", response_model=list[DriverDocumentDTO])
async def my_documents(
    session: AsyncSession = Depends(get_session),
    _: str = Depends(require_core),
    actor: int | None = Depends(tg_user_id),
) -> list[DriverDocumentDTO]:
    driver = await _active_driver_by_tg(session, actor)
    return [_dto(d) for d in await docs.list_for(session, driver.id)]


@router.post("/drivers/me/documents", response_model=DriverDocumentDTO, status_code=201)
async def submit_my_document(
    payload: DriverDocumentSubmit,
    background: BackgroundTasks,
    session: AsyncSession = Depends(get_session),
    _: str = Depends(require_core),
    actor: int | None = Depends(tg_user_id),
) -> DriverDocumentDTO:
    """Водитель прислал фото документа боту (при регистрации или по кнопке)."""
    driver = await _active_driver_by_tg(session, actor)
    doc = await docs.save(
        session, driver, kind=payload.kind, file_id=payload.file_id, file_kind=payload.file_kind,
        source="bot", uploaded_by=actor,
    )
    background.add_task(docs.recognize, doc.id)
    return _dto(doc)


@router.get("/drivers/{driver_id}/documents", response_model=list[DriverDocumentDTO])
async def list_documents(
    driver_id: int,
    session: AsyncSession = Depends(get_session),
    _: str = Depends(require_core),
) -> list[DriverDocumentDTO]:
    await _driver_or_404(session, driver_id)
    return [_dto(d) for d in await docs.list_for(session, driver_id)]


@router.put("/drivers/{driver_id}/documents/{kind}", response_model=DriverDocumentDTO)
async def upload_document(
    driver_id: int,
    kind: str,
    file: UploadFile,
    background: BackgroundTasks,
    session: AsyncSession = Depends(get_session),
    actor: int = Depends(require_perm("drivers")),
) -> DriverDocumentDTO:
    """Фото документа из веб-админки — тем же путём, что фото машины."""
    _kind(kind)
    driver = await _driver_or_404(session, driver_id)
    file_id = await store_photo(file)
    doc = await docs.save(session, driver, kind=kind, file_id=file_id, file_kind="photo", source="web", uploaded_by=actor)
    background.add_task(docs.recognize, doc.id)
    return _dto(doc)


@router.post("/drivers/{driver_id}/documents/{kind}/recognize", response_model=DriverDocumentDTO)
async def recognize_again(
    driver_id: int,
    kind: str,
    background: BackgroundTasks,
    session: AsyncSession = Depends(get_session),
    _: int = Depends(require_perm("drivers")),
) -> DriverDocumentDTO:
    doc = await docs.get(session, driver_id, _kind(kind))
    if doc is None:
        raise NotFound("такого фото нет")
    doc = await docs.mark_pending(session, doc)
    background.add_task(docs.recognize, doc.id)
    return _dto(doc)


@router.delete("/drivers/{driver_id}/documents/{kind}", status_code=204, response_model=None)
async def delete_document(
    driver_id: int,
    kind: str,
    session: AsyncSession = Depends(get_session),
    _: int = Depends(require_perm("drivers")),
) -> Response:
    await docs.delete(session, driver_id, _kind(kind))
    return Response(status_code=204)
