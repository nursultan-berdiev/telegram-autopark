"""Фото документов водителя, распознавание ИИ и загрузка документов из админки."""
from __future__ import annotations

from datetime import date
from unittest.mock import AsyncMock

import pytest
from sqlalchemy import select

from app.clients import ai_gateway, doc_ai
from app.db.models import AdminUser, Car, Document, Driver, DriverDocument
from app.domain import driver_documents as docs
from tests.conftest import CORE_TOKEN
from tests.test_access import USER, _web

JPEG = b"\xff\xd8\xff\xe0\x00\x10JFIF\x00doc-photo"
DRIVER_TG = 7777

PASSPORT_FRONT = {
    "readable": True,
    "full_name": "Асанов Бакыт Маратович",
    "birth_date": "1990-05-12",
    "document_number": "ID1234567",
    "issued_on": "2020-01-10",
    "expires_on": "2030-01-10",
}


@pytest.fixture
def ai(monkeypatch, session_maker):
    """Фоновая задача — в тестовую БД; Telegram и ИИ — подменены."""
    monkeypatch.setattr(docs, "session_factory", session_maker)
    monkeypatch.setattr(docs, "fetch_media", AsyncMock(return_value=(JPEG, "image/jpeg")))
    mock = AsyncMock(return_value=dict(PASSPORT_FRONT))
    monkeypatch.setattr(doc_ai, "recognize_document", mock)
    return mock


@pytest.fixture
def upload(monkeypatch):
    mock = AsyncMock(return_value="WEB_FILE_ID")
    monkeypatch.setattr("app.routers.media.upload_photo", mock)
    return mock


def _driver_headers(tg=DRIVER_TG):
    return {"Authorization": f"Bearer {CORE_TOKEN}", "X-TG-User-Id": str(tg)}


async def _driver(session, **over) -> Driver:
    drv = Driver(tg_user_id=over.pop("tg_user_id", DRIVER_TG), full_name="Асанов Бакыт", phone="+996555000111", inn="12345678901234", **over)
    session.add(drv)
    await session.commit()
    return drv


async def _user(session, perms):
    session.add(AdminUser(tg_user_id=USER, name="Оператор", permissions=perms))
    await session.commit()


# --- из бота -----------------------------------------------------------------


async def test_bot_photo_recognized_into_empty_fields(client, session, ai):
    drv = await _driver(session)
    resp = await client.post(
        "/drivers/me/documents", json={"kind": "passport_front", "file_id": "TG_FILE"}, headers=_driver_headers()
    )
    assert resp.status_code == 201, resp.text
    assert resp.json()["status"] == "pending" and resp.json()["source"] == "bot"
    ai.assert_awaited_once()
    assert ai.await_args.args == ("passport_front", JPEG, "image/jpeg")
    rows = (await client.get(f"/drivers/{drv.id}/documents")).json()
    assert [r["status"] for r in rows] == ["done"]
    assert rows[0]["recognized"]["document_number"] == "ID1234567"
    await session.refresh(drv)
    assert (drv.passport_number, drv.passport_issued_on, drv.passport_expires_on) == ("ID1234567", date(2020, 1, 10), date(2030, 1, 10))
    assert drv.birth_date == date(1990, 5, 12)
    assert drv.full_name == "Асанов Бакыт"  # ФИО не подменяется


async def test_recognition_never_overwrites_filled_fields(client, session, ai):
    drv = await _driver(session, passport_number="AN7654321")
    ai.return_value = {**PASSPORT_FRONT, "personal_number": "22222222222222"}
    await client.post("/drivers/me/documents", json={"kind": "passport_back", "file_id": "F2"}, headers=_driver_headers())
    await session.refresh(drv)
    assert drv.passport_number == "AN7654321" and drv.inn == "12345678901234"
    assert drv.passport_issued_on == date(2020, 1, 10)  # пустое — заполнено


async def test_unreadable_and_failed(client, session, ai):
    drv = await _driver(session)
    ai.return_value = {"readable": False, "note": "сильный блик"}
    await client.post("/drivers/me/documents", json={"kind": "license_front", "file_id": "F3"}, headers=_driver_headers())
    row = (await client.get(f"/drivers/{drv.id}/documents")).json()[0]
    assert (row["status"], row["error"]) == ("unreadable", "сильный блик")
    ai.side_effect = RuntimeError("gateway 500 at http://10.0.0.1")
    await client.post("/drivers/me/documents", json={"kind": "license_front", "file_id": "F4"}, headers=_driver_headers())
    row = (await client.get(f"/drivers/{drv.id}/documents")).json()[0]
    assert row["status"] == "failed" and "10.0.0.1" not in row["error"]


async def test_replacing_photo_resets_and_only_driver_can_submit(client, session, ai):
    await _driver(session)
    await _driver(session, tg_user_id=8888, active=False)
    assert (await client.post("/drivers/me/documents", json={"kind": "passport_front", "file_id": "X"}, headers=_driver_headers(8888))).status_code == 403
    assert (await client.post("/drivers/me/documents", json={"kind": "passport_front", "file_id": "X"}, headers=_driver_headers(5555))).status_code == 403
    assert (await client.post("/drivers/me/documents", json={"kind": "selfie", "file_id": "X"}, headers=_driver_headers())).status_code == 422
    await client.post("/drivers/me/documents", json={"kind": "passport_front", "file_id": "A"}, headers=_driver_headers())
    await client.post("/drivers/me/documents", json={"kind": "passport_front", "file_id": "B"}, headers=_driver_headers())
    mine = (await client.get("/drivers/me/documents", headers=_driver_headers())).json()
    assert len(mine) == 1
    row = await session.scalar(select(DriverDocument))
    assert row.file_id == "B"


# --- из админки --------------------------------------------------------------


async def test_web_upload_recognize_again_delete_and_rights(client, session, ai, upload, admin_headers):
    drv = await _driver(session)
    await _user(session, ["cars"])
    files = {"file": ("pass.jpg", JPEG, "image/jpeg")}
    assert (await client.put(f"/drivers/{drv.id}/documents/passport_front", files=files, headers=_web(USER))).status_code == 403
    assert (await client.put(f"/drivers/{drv.id}/documents/bogus", files=files, headers=admin_headers)).status_code == 422
    resp = await client.put(f"/drivers/{drv.id}/documents/passport_front", files=files, headers=admin_headers)
    assert resp.status_code == 200, resp.text
    assert resp.json()["source"] == "web" and resp.json()["file_rev"]
    assert ai.await_count == 1
    again = await client.post(f"/drivers/{drv.id}/documents/passport_front/recognize", headers=admin_headers)
    assert again.status_code == 200 and ai.await_count == 2
    media = await client.get(f"/media/driver-document/{resp.json()['id']}", headers=admin_headers)
    assert media.status_code in (200, 502)  # байты — через бота; здесь важно, что вид известен
    assert (await client.delete(f"/drivers/{drv.id}/documents/passport_front", headers=admin_headers)).status_code == 204
    assert (await client.get(f"/drivers/{drv.id}/documents")).json() == []


def test_fill_candidates_skips_contradicting_dates():
    drv = Driver(full_name="x", phone="1", inn="1", license_issued_on=date(2024, 1, 1))
    fields = docs.fill_candidates(drv, "license", {"readable": True, "expires_on": "2020-01-01", "categories": "B, C"})
    assert fields == {"license_categories": "B, C"}


# --- разбор ответа ИИ --------------------------------------------------------


def test_clean_drops_garbage():
    out = doc_ai._clean(
        "passport",
        {"readable": True, "birth_date": "12.05.1990", "personal_number": "2 1205 1990 0001", "document_number": "id 123-4567", "issued_by": "  МКК   211041 "},
    )
    assert out == {"readable": True, "document_number": "ID1234567", "issued_by": "МКК 211041"}
    assert doc_ai._clean("passport", {"personal_number": "21205199000012"})["personal_number"] == "21205199000012"


async def test_http_backend_sends_schema(monkeypatch):
    seen = {}

    async def fake_post(path, payload):
        seen.update(path=path, **payload)
        return {"data": {"readable": True, "categories": "B", "issued_on": "2019-03-01"}}

    monkeypatch.setattr(ai_gateway.settings, "ai_backend", "http")
    monkeypatch.setattr(ai_gateway, "_gateway_post", fake_post)
    out = await doc_ai.recognize_document("license_back", JPEG, "image/jpeg")
    assert out == {"readable": True, "categories": "B", "issued_on": "2019-03-01"}
    assert seen["path"] == "/v1/extract" and "categories" in seen["schema"] and "удостоверение" in seen["instruction"]


# --- документы машины и общие: загрузка из админки ---------------------------


@pytest.fixture
def stored(monkeypatch):
    mock = AsyncMock(return_value={"file_id": "DOC_FID", "file_kind": "document", "file_name": "osago.pdf", "file_size": 2048})
    monkeypatch.setattr("app.routers.media.upload_file", mock)
    return mock


async def test_upload_car_document_pdf_and_photo(client, session, stored, admin_headers):
    car = Car(plate="01KG900AAA")
    session.add(car)
    await session.commit()
    resp = await client.post(
        "/documents/upload", data={"title": " ОСАГО ", "car_id": str(car.id)}, files={"file": ("osago.pdf", b"%PDF-1.7 x", "application/pdf")}, headers=admin_headers
    )
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert (body["title"], body["car_id"], body["file_kind"], body["file_name"]) == ("ОСАГО", car.id, "document", "osago.pdf")
    assert stored.await_args.kwargs == {"as_document": True}
    stored.return_value = {"file_id": "PH", "file_kind": "photo", "file_name": "tp.jpg", "file_size": 10}
    photo = await client.post("/documents/upload", data={"title": "Техпаспорт"}, files={"file": ("tp.jpg", JPEG, "image/jpeg")}, headers=admin_headers)
    assert photo.status_code == 201 and photo.json()["car_id"] is None and photo.json()["file_kind"] == "photo"
    assert stored.await_args.kwargs == {}


async def test_document_rights_by_section(client, session, stored):
    car = Car(plate="01KG901AAA")
    session.add(car)
    await session.commit()
    await _user(session, ["cars"])
    f = {"file": ("a.pdf", b"%PDF x", "application/pdf")}
    ok = await client.post("/documents/upload", data={"title": "Полис", "car_id": str(car.id)}, files=f, headers=_web(USER))
    assert ok.status_code == 201
    common = await client.post("/documents/upload", data={"title": "Правила"}, files=f, headers=_web(USER))
    assert common.status_code == 403
    doc_id = ok.json()["id"]
    assert (await client.patch(f"/documents/{doc_id}", json={"title": "Полис 2027"}, headers=_web(USER))).status_code == 200
    session.add(Document(car_id=None, title="Общий", file_id="Z", file_kind="photo", created_by=1))
    await session.commit()
    common_id = (await client.get("/documents/common")).json()[0]["id"]
    assert (await client.delete(f"/documents/{common_id}", headers=_web(USER))).status_code == 403
    assert (await client.delete(f"/documents/{doc_id}", headers=_web(USER))).status_code == 204


async def test_upload_document_validation(client, session, stored, admin_headers):
    empty_title = await client.post("/documents/upload", data={"title": "  "}, files={"file": ("a.pdf", b"%PDF", "application/pdf")}, headers=admin_headers)
    assert empty_title.status_code == 422
    stored.assert_not_awaited()
    no_car = await client.post("/documents/upload", data={"title": "x", "car_id": "999"}, files={"file": ("a.pdf", b"%PDF", "application/pdf")}, headers=admin_headers)
    assert no_car.status_code == 404
    big = await client.post("/documents/upload", data={"title": "x"}, files={"file": ("a.pdf", b"0" * (20 * 1024 * 1024 + 1), "application/pdf")}, headers=admin_headers)
    assert big.status_code == 413
