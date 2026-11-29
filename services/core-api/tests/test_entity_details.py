"""Карточки водителя и машины: анкета, паспорт машины, замена фото, срок фотоконтроля."""
from __future__ import annotations

from datetime import date, timedelta
from unittest.mock import AsyncMock

import pytest

from app.clients.bot_media import BotMediaError
from app.db.models import AdminUser, Car, CarStatus, Driver, PhotoSchedule
from app.routers._dto import file_rev
from tests.test_access import USER, _bot, _web

JPEG = b"\xff\xd8\xff\xe0\x00\x10JFIF\x00rest-of-photo"


@pytest.fixture
def upload(monkeypatch):
    mock = AsyncMock(return_value="NEW_FILE_ID")
    monkeypatch.setattr("app.routers.media.upload_photo", mock)
    return mock


async def _car(session, plate="01KG500AAA", **over) -> Car:
    car = Car(plate=plate, **over)
    session.add(car)
    await session.commit()
    return car


async def _driver(session, car=None, tg=4242) -> Driver:
    drv = Driver(tg_user_id=tg, full_name="Асанов Бакыт", phone="+996555000111", inn="12345678901234", car_id=car.id if car else None)
    session.add(drv)
    if car:
        car.status = CarStatus.occupied
    await session.commit()
    return drv


async def _user(session, perms):
    session.add(AdminUser(tg_user_id=USER, name="Оператор", permissions=perms))
    await session.commit()


# --- анкета водителя ---------------------------------------------------------


async def test_driver_profile_saved_normalized_and_returned(client, session, admin_headers):
    drv = await _driver(session)
    resp = await client.patch(
        f"/drivers/{drv.id}",
        json={
            "birth_date": "1990-05-12",
            "address": "  Бишкек, ул. Токтогула 1 ",
            "emergency_contact": "жена Айгуль +996700111222",
            "passport_number": "id 1234567",
            "passport_issued_by": "МКК 211041",
            "passport_issued_on": "2020-01-10",
            "passport_expires_on": "2030-01-10",
            "license_number": "kg 123 456",
            "license_categories": "b, c",
            "license_issued_on": "2015-03-01",
            "license_expires_on": "2025-03-01",
            "note": "надёжный",
        },
        headers=admin_headers,
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["passport_number"] == "ID1234567"
    assert body["license_number"] == "KG123456"
    assert body["license_categories"] == "B, C"
    assert body["address"] == "Бишкек, ул. Токтогула 1"
    assert (body["birth_date"], body["passport_expires_on"]) == ("1990-05-12", "2030-01-10")
    # Карточка водителя отдаёт то же самое.
    again = (await client.get(f"/drivers/{drv.id}", headers=admin_headers)).json()["driver"]
    assert again["emergency_contact"] == "жена Айгуль +996700111222" and again["note"] == "надёжный"


async def test_driver_profile_empty_clears_and_bad_dates_rejected(client, session, admin_headers):
    drv = await _driver(session)
    await client.patch(f"/drivers/{drv.id}", json={"address": "Ош", "passport_issued_on": "2020-01-10"}, headers=admin_headers)
    cleared = await client.patch(f"/drivers/{drv.id}", json={"address": "  ", "passport_issued_on": None}, headers=admin_headers)
    assert (cleared.json()["address"], cleared.json()["passport_issued_on"]) == (None, None)
    reversed_ = await client.patch(
        f"/drivers/{drv.id}", json={"license_issued_on": "2020-01-01", "license_expires_on": "2019-01-01"}, headers=admin_headers
    )
    assert reversed_.status_code == 422 and "удостоверения" in reversed_.json()["detail"]
    future = await client.patch(f"/drivers/{drv.id}", json={"birth_date": (date.today() + timedelta(days=1)).isoformat()}, headers=admin_headers)
    assert future.status_code == 422
    # Отказ не оставил полузаписанных полей.
    assert (await client.get(f"/drivers/{drv.id}", headers=admin_headers)).json()["driver"]["license_issued_on"] is None


async def test_driver_edit_needs_drivers_right(client, session):
    drv = await _driver(session)
    await _user(session, ["cars"])
    denied = await client.patch(f"/drivers/{drv.id}", json={"note": "x"}, headers=_web(USER))
    assert denied.status_code == 403
    await session.execute(AdminUser.__table__.update().values(permissions=["drivers"]))
    await session.commit()
    ok = await client.patch(f"/drivers/{drv.id}", json={"note": "x"}, headers=_bot(USER))
    assert ok.status_code == 200


# --- паспорт машины ----------------------------------------------------------


async def test_car_details_saved_and_in_overview(client, session, admin_headers):
    car = await _car(session)
    resp = await client.patch(
        f"/cars/{car.id}",
        json={
            "year": 2019,
            "color": "белый",
            "vin": "kmh ct41daeu123456",
            "sts_number": "kg 0123456",
            "registered_owner": "ОсОО «Автопарк»",
            "fuel_type": "gas_methane",
            "transmission": "automatic",
            "osago_until": "2027-02-01",
            "note": "после ДТП крыло",
        },
        headers=admin_headers,
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert (body["vin"], body["sts_number"], body["year"]) == ("KMHCT41DAEU123456", "KG0123456", 2019)
    assert (body["fuel_type"], body["transmission"], body["osago_until"]) == ("gas_methane", "automatic", "2027-02-01")
    got = (await client.get(f"/cars/{car.id}", headers=admin_headers)).json()
    assert got["registered_owner"] == "ОсОО «Автопарк»" and got["note"] == "после ДТП крыло"


async def test_car_details_validation(client, session, admin_headers):
    car = await _car(session)
    assert (await client.patch(f"/cars/{car.id}", json={"year": 1800}, headers=admin_headers)).status_code == 422
    assert (await client.patch(f"/cars/{car.id}", json={"fuel_type": "coal"}, headers=admin_headers)).status_code == 422
    assert (await client.patch(f"/cars/{car.id}", json={"transmission": "x"}, headers=admin_headers)).status_code == 422
    cleared = await client.patch(f"/cars/{car.id}", json={"fuel_type": "", "color": None}, headers=admin_headers)
    assert cleared.status_code == 200 and cleared.json()["fuel_type"] is None


async def test_car_edit_needs_cars_right(client, session):
    car = await _car(session)
    await _user(session, ["drivers", "engine"])
    assert (await client.patch(f"/cars/{car.id}", json={"color": "синий"}, headers=_web(USER))).status_code == 403


# --- замена фото -------------------------------------------------------------


async def test_replace_car_photo_goes_through_bot_and_changes_rev(client, session, admin_headers, upload):
    car = await _car(session, photo_file_id="OLD", photo_path="/files/old.jpg")
    resp = await client.put(f"/cars/{car.id}/photo", files={"file": ("car.jpg", JPEG, "image/jpeg")}, headers=admin_headers)
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["photo_file_id"] == "NEW_FILE_ID" and body["photo_path"] is None
    assert body["photo_rev"] == file_rev("NEW_FILE_ID") != file_rev("OLD")
    data, filename, content_type = upload.await_args.args
    assert (data, filename, content_type) == (JPEG, "car.jpg", "image/jpeg")
    card = next(c for c in (await client.get("/cars/overview", headers=admin_headers)).json() if c["id"] == car.id)
    assert card["has_photo"] and card["photo_rev"] == body["photo_rev"]


async def test_photo_type_by_content_not_name(client, session, admin_headers, upload):
    car = await _car(session)
    resp = await client.put(f"/cars/{car.id}/photo", files={"file": ("car.jpg", b"<svg onload=alert(1)>", "image/jpeg")}, headers=admin_headers)
    assert resp.status_code == 415
    upload.assert_not_awaited()


async def test_photo_too_big_413(client, session, admin_headers, upload):
    car = await _car(session)
    big = JPEG + b"0" * (10 * 1024 * 1024)
    resp = await client.put(f"/cars/{car.id}/photo", files={"file": ("car.jpg", big, "image/jpeg")}, headers=admin_headers)
    assert resp.status_code == 413
    upload.assert_not_awaited()


async def test_bot_down_keeps_old_photo(client, session, admin_headers, monkeypatch):
    car = await _car(session, photo_file_id="OLD")
    monkeypatch.setattr("app.routers.media.upload_photo", AsyncMock(side_effect=BotMediaError("bot:8081 down")))
    resp = await client.put(f"/cars/{car.id}/photo", files={"file": ("car.jpg", JPEG, "image/jpeg")}, headers=admin_headers)
    assert resp.status_code == 502 and "8081" not in resp.text
    await session.refresh(car)
    assert car.photo_file_id == "OLD"


async def test_replace_selfie_and_rights(client, session, admin_headers, upload):
    drv = await _driver(session)
    await _user(session, ["cars"])
    denied = await client.put(f"/drivers/{drv.id}/selfie", files={"file": ("me.png", b"\x89PNG\r\n\x1a\nxx", "image/png")}, headers=_web(USER))
    assert denied.status_code == 403
    car = await _car(session, plate="01KG501AAA")
    assert (await client.put(f"/cars/{car.id}/photo", files={"file": ("c.jpg", JPEG, "image/jpeg")}, headers=_web(USER))).status_code == 200
    ok = await client.put(f"/drivers/{drv.id}/selfie", files={"file": ("me.png", b"\x89PNG\r\n\x1a\nxx", "image/png")}, headers=admin_headers)
    assert ok.status_code == 200 and ok.json()["selfie_rev"] == file_rev("NEW_FILE_ID")


async def test_upload_photo_client_posts_multipart_to_bot(monkeypatch):
    import httpx

    from app.clients import bot_media

    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"] = str(request.url)
        seen["auth"] = request.headers["authorization"]
        seen["body"] = request.content
        return httpx.Response(200, json={"file_id": "FID"})

    real = httpx.AsyncClient
    monkeypatch.setattr(bot_media.httpx, "AsyncClient", lambda **kw: real(transport=httpx.MockTransport(handler), **kw))
    monkeypatch.setattr(bot_media.settings, "bot_media_url", "http://bot:8081/")
    assert await bot_media.upload_photo(JPEG, "car.jpg", "image/jpeg") == "FID"
    assert seen["url"] == "http://bot:8081/upload" and seen["auth"].startswith("Bearer ")
    assert JPEG in seen["body"]


# --- срок фотоконтроля -------------------------------------------------------


async def test_move_photo_due(client, session, admin_headers):
    car = await _car(session)
    drv = await _driver(session, car)
    due = date.today() + timedelta(days=10)
    resp = await client.put(f"/drivers/{drv.id}/photo-schedule", json={"next_due_on": due.isoformat()}, headers=admin_headers)
    assert resp.status_code == 200, resp.text
    assert resp.json()["next_due_on"] == due.isoformat()
    row = await session.scalar(PhotoSchedule.__table__.select().where(PhotoSchedule.driver_id == drv.id))
    assert row is not None
    past = await client.put(
        f"/drivers/{drv.id}/photo-schedule", json={"next_due_on": (date.today() - timedelta(days=2)).isoformat()}, headers=admin_headers
    )
    assert past.status_code == 422


async def test_move_photo_due_needs_car_and_right(client, session, admin_headers):
    drv = await _driver(session)
    no_car = await client.put(f"/drivers/{drv.id}/photo-schedule", json={"next_due_on": date.today().isoformat()}, headers=admin_headers)
    assert no_car.status_code == 409
    await _user(session, ["payments"])
    denied = await client.put(f"/drivers/{drv.id}/photo-schedule", json={"next_due_on": date.today().isoformat()}, headers=_web(USER))
    assert denied.status_code == 403
