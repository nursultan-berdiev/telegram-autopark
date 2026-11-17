"""Правка из админки: машина, водитель, штраф (у штрафа из tolom.kg — не всё)."""
from __future__ import annotations

from decimal import Decimal

from app.db.models import Driver
from app.domain import cars as cars_service
from app.domain import fines as fines_service


async def _car(session, plate="01KG100AAA"):
    return await cars_service.create_car(session, plate=plate, model="Sonata", photo_file_id=None, photo_path=None)


async def test_car_plate_and_model(client, session, admin_headers):
    car = await _car(session)
    other = await _car(session, "01KG200BBB")
    resp = await client.patch(f"/cars/{car.id}", json={"plate": " 01kg101aaa ", "model": "Hyundai Sonata"}, headers=admin_headers)
    assert resp.status_code == 200
    assert (resp.json()["plate"], resp.json()["model"]) == ("01KG101AAA", "Hyundai Sonata")
    taken = await client.patch(f"/cars/{car.id}", json={"plate": other.plate}, headers=admin_headers)
    assert taken.status_code == 409
    empty = await client.patch(f"/cars/{car.id}", json={"plate": "  "}, headers=admin_headers)
    assert empty.status_code == 422


async def test_driver_contacts(client, session, admin_headers):
    car = await _car(session)
    drv = Driver(tg_user_id=4242, full_name="Иванов", phone="+996", inn="1", car_id=car.id)
    session.add(drv)
    await session.commit()
    resp = await client.patch(f"/drivers/{drv.id}", json={"full_name": "  Иванов   Иван ", "phone": "+996555000111"}, headers=admin_headers)
    assert resp.status_code == 200
    body = resp.json()
    assert (body["full_name"], body["phone"], body["inn"], body["tg_user_id"]) == ("Иванов Иван", "+996555000111", "1", 4242)


async def test_tolom_fine_only_driver_and_note(client, session, admin_headers):
    car = await _car(session)
    await fines_service.import_fines(
        session, [fines_service.FineImportRow(plate=car.plate, external_ref="R1", amount=Decimal("1000"))], source="tolom"
    )
    fine = (await fines_service.list_fines(session, car.id))[0]
    locked = await client.patch(f"/fines/{fine.id}", json={"amount": "500"}, headers=admin_headers)
    assert locked.status_code == 422 and "tolom" in locked.json()["detail"]
    ok = await client.patch(f"/fines/{fine.id}", json={"note": "водитель признал"}, headers=admin_headers)
    assert ok.status_code == 200 and ok.json()["note"] == "водитель признал"


async def test_manual_fine_fully_editable(client, session, admin_headers):
    car = await _car(session)
    fine = await fines_service.add_fine(session, car.id, amount=Decimal("700"), external_ref="M1")
    resp = await client.patch(
        f"/fines/{fine.id}",
        json={"amount": "750", "amount_to_pay": "375", "violation_title": "Разметка", "place": "Бишкек", "external_ref": "M2"},
        headers=admin_headers,
    )
    body = resp.json()
    assert resp.status_code == 200
    assert (float(body["amount"]), float(body["amount_to_pay"]), body["violation_title"], body["external_ref"]) == (750, 375, "Разметка", "M2")
    neg = await client.patch(f"/fines/{fine.id}", json={"amount": "-1"}, headers=admin_headers)
    assert neg.status_code == 422
