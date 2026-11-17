"""Правка настроек на месте: документы, ТО, правила, период расписания."""
from __future__ import annotations

import pytest

from app.db.models import AdminUser, Car
from app.domain import maintenance as maint_service
from app.domain import periodic as periodic_service
from app.errors import Validation
from app.rules.evaluators import validate_params
from tests.conftest import CORE_TOKEN

USER = 5005
TASK = "app.tasks.ping.ping"


def _bot(tg):
    return {"Authorization": f"Bearer {CORE_TOKEN}", "X-TG-User-Id": str(tg)}


async def _user(session, perms):
    session.add(AdminUser(tg_user_id=USER, name="Оператор", permissions=perms, active=True))
    await session.commit()


async def _car(session):
    car = Car(plate="01KG001AAA")
    session.add(car)
    await session.commit()
    return car


async def _doc(client, admin_headers, car_id=None):
    body = {"car_id": car_id, "title": "ОСАГО", "file_id": "f1", "file_kind": "document"}
    resp = await client.post("/documents", json=body, headers=admin_headers)
    assert resp.status_code == 201
    return resp.json()["id"]


# --- документы ---------------------------------------------------------------


async def test_document_rename_keeps_file(client, admin_headers):
    doc_id = await _doc(client, admin_headers)
    resp = await client.patch(f"/documents/{doc_id}", json={"title": "  Полис  "}, headers=admin_headers)
    assert resp.status_code == 200
    body = resp.json()
    assert body["title"] == "Полис" and body["file_id"] == "f1"


async def test_document_rename_rejects_empty_and_missing(client, admin_headers):
    doc_id = await _doc(client, admin_headers)
    assert (await client.patch(f"/documents/{doc_id}", json={"title": "  "}, headers=admin_headers)).status_code == 422
    assert (await client.patch("/documents/9999", json={"title": "x"}, headers=admin_headers)).status_code == 404


async def test_document_rename_needs_settings_right(client, session, admin_headers):
    doc_id = await _doc(client, admin_headers)
    await _user(session, ["cars"])
    resp = await client.patch(f"/documents/{doc_id}", json={"title": "x"}, headers=_bot(USER))
    assert resp.status_code == 403


# --- ТО ----------------------------------------------------------------------


async def test_maintenance_delete(client, session, admin_headers):
    car = await _car(session)
    await maint_service.upsert_item(session, car.id, type="масло", interval_km=10000)
    url = f"/cars/{car.id}/maintenance/масло"
    assert (await client.delete(url, headers=admin_headers)).status_code == 204
    assert (await client.get(f"/cars/{car.id}/maintenance")).json() == []
    assert (await client.delete(url, headers=admin_headers)).status_code == 404


async def test_maintenance_delete_needs_cars_right(client, session):
    car = await _car(session)
    await maint_service.upsert_item(session, car.id, type="масло", interval_km=10000)
    await _user(session, ["settings"])
    resp = await client.delete(f"/cars/{car.id}/maintenance/масло", headers=_bot(USER))
    assert resp.status_code == 403
    assert len(await maint_service.list_items(session, car.id)) == 1


# --- правила -----------------------------------------------------------------


@pytest.mark.parametrize(
    ("rule_type", "params", "ok"),
    [
        ("overdue_payment", {"min_days": 3, "min_debt": "0"}, True),
        ("overdue_payment", {"min_days": 0}, False),
        ("overdue_payment", {"min_debt": -1}, False),
        ("fines_count", {"count": 3, "window_days": None}, True),
        ("fines_count", {"count": 0}, False),
        ("fines_count", {"count": 2.5}, False),
        ("fines_count", {"count": "abc"}, False),
        ("maintenance_km", {"grace_km": 0}, True),
        ("maintenance_km", {"grace_km": -5}, False),
        ("maintenance_km", {"grace_km": True}, False),
    ],
)
def test_validate_params(rule_type, params, ok):
    assert (validate_params(rule_type, params) is None) is ok


async def test_rule_api_rejects_bad_params(client, admin_headers):
    bad = {"type": "fines_count", "params": {"count": 0}}
    assert (await client.post("/rules", json=bad, headers=admin_headers)).status_code == 422
    good = await client.post("/rules", json={"type": "fines_count", "params": {"count": 2}}, headers=admin_headers)
    assert good.status_code == 201
    rid = good.json()["id"]
    put = await client.put(f"/rules/{rid}", json={"type": "fines_count", "params": {"count": -1}}, headers=admin_headers)
    assert put.status_code == 422


# --- период расписания -------------------------------------------------------


async def test_period_type_switch_via_patch(client, session, admin_headers):
    row = await periodic_service.create_task(session, name="a", task=TASK, interval_seconds=3600)
    url = f"/periodic-tasks/{row.id}"
    resp = await client.patch(url, json={"interval_seconds": None, "crontab": "0 9 * * *"}, headers=admin_headers)
    assert resp.status_code == 200
    assert (resp.json()["interval_seconds"], resp.json()["crontab"]) == (None, "0 9 * * *")
    back = await client.patch(url, json={"interval_seconds": 120, "crontab": None}, headers=admin_headers)
    assert (back.json()["interval_seconds"], back.json()["crontab"]) == (120, None)
    # Оба сразу — отказ: ровно один способ задать период.
    both = await client.patch(url, json={"interval_seconds": 120, "crontab": "0 9 * * *"}, headers=admin_headers)
    assert both.status_code == 422


async def test_period_switch_without_clearing_old_is_rejected(session):
    row = await periodic_service.create_task(session, name="b", task=TASK, interval_seconds=3600)
    with pytest.raises(Validation):
        await periodic_service.update_task(session, row.id, crontab="0 9 * * *")
