"""Поля штрафа и оплаты, которые правятся из админки на месте."""
from __future__ import annotations

from decimal import Decimal

from app.db.models import AdminUser, Payment
from app.domain import cars as cars_service
from app.domain import drivers as drivers_service
from app.domain import fines as fines_service
from tests.conftest import CORE_TOKEN

USER = 5005  # не в ADMIN_IDS


def _bot(tg):
    return {"Authorization": f"Bearer {CORE_TOKEN}", "X-TG-User-Id": str(tg)}


async def _car(session, plate="01KG100AAA"):
    return await cars_service.create_car(session, plate=plate, model=None, photo_file_id=None, photo_path=None)


async def _manual_fine(client, car, admin_headers, **body):
    resp = await client.post(f"/cars/{car.id}/fines", json={"amount": "1000", **body}, headers=admin_headers)
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _tolom_fine(session, car):
    await fines_service.import_fines(
        session, [fines_service.FineImportRow(plate=car.plate, external_ref="T1", amount=Decimal("500"))], source="tolom"
    )
    return (await fines_service.list_fines(session, car.id))[0]


async def test_create_manual_fine_keeps_author_and_driver(client, session, admin_headers):
    car = await _car(session)
    driver = await drivers_service.register_driver(
        session, tg_user_id=1, full_name="Иван", phone="+1", inn="1", selfie_file_id=None, selfie_path=None, car_id=car.id
    )
    body = await _manual_fine(client, car, admin_headers, note="Парковка", external_ref="M-1")
    assert body["source"] == "manual" and body["driver_id"] == driver.id
    assert body["created_by"] is not None and body["created_at"] is not None
    assert body["note"] == "Парковка" and body["last_seen_source"] is None


async def test_manual_fine_new_fields_are_editable(client, session, admin_headers):
    car = await _car(session)
    fine = await _manual_fine(client, car, admin_headers)
    patch = {
        "payment_code": " 1234567 ",
        "delivery_date": "2026-11-01",
        "discount_until": "2026-11-21",
        "protocol_kind": "bg",
        "currency": "kgs",
    }
    resp = await client.patch(f"/fines/{fine['id']}", json=patch, headers=admin_headers)
    assert resp.status_code == 200, resp.text
    got = resp.json()
    assert (got["payment_code"], got["delivery_date"], got["discount_until"], got["protocol_kind"], got["currency"]) == (
        "1234567", "2026-11-01", "2026-11-21", "bg", "KGS",
    )
    cleared = await client.patch(f"/fines/{fine['id']}", json={"payment_code": "", "delivery_date": None}, headers=admin_headers)
    assert cleared.json()["payment_code"] is None and cleared.json()["delivery_date"] is None


async def test_unknown_protocol_kind_is_rejected(client, session, admin_headers):
    car = await _car(session)
    fine = await _manual_fine(client, car, admin_headers)
    resp = await client.patch(f"/fines/{fine['id']}", json={"protocol_kind": "xx"}, headers=admin_headers)
    assert resp.status_code == 422


async def test_tolom_fine_service_fields_are_locked(client, session, admin_headers):
    car = await _car(session)
    fine = await _tolom_fine(session, car)
    for body in (
        {"payment_code": "1"}, {"delivery_date": "2026-11-01"}, {"discount_until": "2026-11-21"},
        {"protocol_kind": "bg"}, {"currency": "KGS"},
    ):
        resp = await client.patch(f"/fines/{fine.id}", json=body, headers=admin_headers)
        assert resp.status_code == 422, body
        assert "tolom.kg" in resp.json()["detail"]
    ok = await client.patch(f"/fines/{fine.id}", json={"note": "ок"}, headers=admin_headers)
    assert ok.status_code == 200 and ok.json()["note"] == "ок"


async def _payment(session):
    car = await _car(session, "01KG200AAA")
    driver = await drivers_service.register_driver(
        session, tg_user_id=2, full_name="Пётр", phone="+2", inn="2", selfie_file_id=None, selfie_path=None, car_id=car.id
    )
    payment = Payment(driver_id=driver.id, car_id=car.id, amount=Decimal("1000"))
    session.add(payment)
    await session.commit()
    return payment


async def test_payment_note_saved_without_recalc(client, session, admin_headers):
    payment = await _payment(session)
    resp = await client.patch(f"/payments/{payment.id}", json={"note": "  Чек читался плохо "}, headers=admin_headers)
    assert resp.status_code == 200, resp.text
    assert resp.json()["note"] == "Чек читался плохо" and resp.json()["needs_recalc"] is False
    cleared = await client.patch(f"/payments/{payment.id}", json={"note": " "}, headers=admin_headers)
    assert cleared.json()["note"] is None


async def test_payment_note_with_amount_marks_recalc(client, session, admin_headers):
    payment = await _payment(session)
    resp = await client.patch(f"/payments/{payment.id}", json={"amount": "180", "note": "1800 вместо 180"}, headers=admin_headers)
    assert resp.json()["needs_recalc"] is True and resp.json()["note"] == "1800 вместо 180"


async def test_sections_are_checked(client, session, admin_headers):
    car = await _car(session)
    fine = await _manual_fine(client, car, admin_headers)
    payment = await _payment(session)
    session.add(AdminUser(tg_user_id=USER, name="Оператор", permissions=["cars"], active=True))
    await session.commit()
    assert (await client.patch(f"/fines/{fine['id']}", json={"payment_code": "1"}, headers=_bot(USER))).status_code == 403
    assert (await client.post(f"/cars/{car.id}/fines", json={"amount": "1"}, headers=_bot(USER))).status_code == 403
    assert (await client.patch(f"/payments/{payment.id}", json={"note": "x"}, headers=_bot(USER))).status_code == 403
