"""Роутер documents: документы машин и общие документы парка.

Загружает и удаляет только админ (проверка по X-TG-User-Id на сервере). Читает
бот сервисным токеном: какую машину показать водителю, бот берёт из его роли.
"""
from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Form, Response, UploadFile
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import need, require_access, require_core
from app.domain.access import Access
from app.db.models import Document
from app.db.session import get_session
from app.domain import cars as cars_service
from app.domain import documents as documents_service
from app.errors import NotFound
from app.routers.media import store_document
from contracts import DocumentCreate, DocumentDTO, DocumentPatch

router = APIRouter()


def _utc(dt: datetime | None) -> datetime | None:
    # SQLite в тестах отдаёт naive datetime — приводим к UTC для контракта.
    if dt is not None and dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


def _dto(document: Document) -> DocumentDTO:
    return DocumentDTO(
        id=document.id,
        car_id=document.car_id,
        title=document.title,
        file_id=document.file_id,
        file_kind=document.file_kind,
        file_name=document.file_name,
        file_size=document.file_size,
        created_by=document.created_by,
        created_at=_utc(document.created_at),
    )


@router.get("/cars/{car_id}/documents", response_model=list[DocumentDTO])
async def list_car_documents(
    car_id: int,
    session: AsyncSession = Depends(get_session),
    _: str = Depends(require_core),
) -> list[DocumentDTO]:
    if await cars_service.get_car(session, car_id) is None:
        raise NotFound(f"машина {car_id} не найдена")
    rows = await documents_service.list_documents(session, car_id=car_id)
    return [_dto(d) for d in rows]


# Раньше /documents/{document_id}: иначе «common» разбирался бы как id и давал 422.
@router.get("/documents/common", response_model=list[DocumentDTO])
async def list_common_documents(
    session: AsyncSession = Depends(get_session),
    _: str = Depends(require_core),
) -> list[DocumentDTO]:
    rows = await documents_service.list_documents(session, car_id=None)
    return [_dto(d) for d in rows]


@router.get("/documents/{document_id}", response_model=DocumentDTO)
async def get_document(
    document_id: int,
    session: AsyncSession = Depends(get_session),
    _: str = Depends(require_core),
) -> DocumentDTO:
    document = await documents_service.get_document(session, document_id)
    if document is None:
        raise NotFound(f"документ {document_id} не найден")
    return _dto(document)


def _section(car_id: int | None) -> str:
    # Документ машины — часть машины, общий документ парка — настройки.
    return "cars" if car_id is not None else "settings"


@router.post("/documents", response_model=DocumentDTO, status_code=201)
async def add_document(
    payload: DocumentCreate,
    session: AsyncSession = Depends(get_session),
    access: Access = Depends(require_access),
) -> DocumentDTO:
    need(access, _section(payload.car_id))
    actor = access.tg_user_id
    document = await documents_service.add_document(
        session,
        car_id=payload.car_id,
        title=payload.title,
        file_id=payload.file_id,
        file_kind=payload.file_kind,
        file_name=payload.file_name,
        file_size=payload.file_size,
        created_by=actor,
    )
    return _dto(document)


@router.post("/documents/upload", response_model=DocumentDTO, status_code=201)
async def upload_document(
    file: UploadFile,
    title: str = Form(...),
    car_id: int | None = Form(default=None),
    session: AsyncSession = Depends(get_session),
    access: Access = Depends(require_access),
) -> DocumentDTO:
    """Документ из веб-админки: файл уходит в Telegram тем же путём, что фото машины."""
    need(access, _section(car_id))
    if car_id is not None and await cars_service.get_car(session, car_id) is None:
        raise NotFound(f"машина {car_id} не найдена")
    documents_service.check_title(title)  # до загрузки: пустое название не должно стоить отправки в Telegram
    stored = await store_document(file)
    document = await documents_service.add_document(
        session,
        car_id=car_id,
        title=title,
        file_id=stored["file_id"],
        file_kind=stored.get("file_kind", "document"),
        file_name=(stored.get("file_name") or file.filename or None),
        file_size=stored.get("file_size"),
        created_by=access.tg_user_id,
    )
    return _dto(document)


async def _document_or_404(session: AsyncSession, document_id: int) -> Document:
    document = await documents_service.get_document(session, document_id)
    if document is None:
        raise NotFound(f"документ {document_id} не найден")
    return document


@router.patch("/documents/{document_id}", response_model=DocumentDTO)
async def rename_document(
    document_id: int,
    payload: DocumentPatch,
    session: AsyncSession = Depends(get_session),
    access: Access = Depends(require_access),
) -> DocumentDTO:
    need(access, _section((await _document_or_404(session, document_id)).car_id))
    document = await documents_service.rename_document(session, document_id, payload.title)
    if document is None:
        raise NotFound(f"документ {document_id} не найден")
    return _dto(document)


@router.delete("/documents/{document_id}", status_code=204, response_model=None)
async def delete_document(
    document_id: int,
    session: AsyncSession = Depends(get_session),
    access: Access = Depends(require_access),
) -> Response:
    need(access, _section((await _document_or_404(session, document_id)).car_id))
    if not await documents_service.delete_document(session, document_id):
        raise NotFound(f"документ {document_id} не найден")
    return Response(status_code=204)
