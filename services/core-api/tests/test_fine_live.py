"""Страница штрафа: сверка с tolom.kg на момент открытия, без записи в БД."""
from __future__ import annotations

import copy
from decimal import Decimal

import pytest

from app.domain import cars as cars_service
from app.domain import fine_live
from app.domain import fines as fines_service
from app.fines_sources import CheckResult
from tests.test_tolom_parser import REAL_WITH_FINES

REF = "02-08-051-01-7-000001"


@pytest.fixture(autouse=True)
def _fresh_cache():
    fine_live._cache.clear()
    yield
    fine_live._cache.clear()


def _answer(monkeypatch, result_for):
    calls = []

    def fake(plate):
        calls.append(plate)
        return result_for(plate)

    monkeypatch.setattr(fine_live, "_check", fake)
    return calls


async def _fine(session, *, source="tolom", ref=REF, plate="01KG000AAA"):
    car = await cars_service.create_car(session, plate=plate, model=None, photo_file_id=None, photo_path=None)
    await fines_service.import_fines(
        session,
        [fines_service.FineImportRow(plate=car.plate, external_ref=ref, amount=Decimal("1000"))],
        source=source,
    )
    return (await fines_service.list_fines(session, car.id))[0]


async def test_listed_fine_brings_place_amounts_and_vehicle(client, session, admin_headers, monkeypatch):
    fine = await _fine(session)
    calls = _answer(monkeypatch, lambda p: CheckResult(p, payload=copy.deepcopy(REAL_WITH_FINES)))

    body = (await client.get(f"/fines/{fine.id}/live", headers=admin_headers)).json()
    assert body["state"] == "listed"
    assert body["place"] == 'а/д "Балыкчы-Каракол" 28.6-й км'
    assert float(body["amount_to_pay"]) == 300
    assert body["discount_days_left"] == 30
    assert body["protocol_kind"] == "bg"
    assert (body["vehicle_brand"], body["vehicle_year"], body["vehicle_color"]) == ("HYUNDAI", "2019", "белый")

    # Повторное открытие — из кэша, в сервис второй раз не ходим.
    await client.get(f"/fines/{fine.id}/live", headers=admin_headers)
    assert calls == ["01KG000AAA"]


async def test_fine_gone_from_service_is_missing_only_when_totals_match(client, session, admin_headers, monkeypatch):
    fine = await _fine(session, ref="02-08-051-01-7-999999")
    _answer(monkeypatch, lambda p: CheckResult(p, payload=copy.deepcopy(REAL_WITH_FINES)))
    body = (await client.get(f"/fines/{fine.id}/live", headers=admin_headers)).json()
    assert body["state"] == "missing"

    fine_live._cache.clear()
    broken = copy.deepcopy(REAL_WITH_FINES)
    broken["totalPenalties"] = 5  # сервис насчитал больше, чем мы разобрали
    _answer(monkeypatch, lambda p: CheckResult(p, payload=broken))
    body = (await client.get(f"/fines/{fine.id}/live", headers=admin_headers)).json()
    assert body["state"] == "unknown"


async def test_manual_fine_is_not_checked(client, session, admin_headers, monkeypatch):
    fine = await _fine(session, source="manual", ref="demo-1")
    calls = _answer(monkeypatch, lambda p: CheckResult(p, payload={}))
    body = (await client.get(f"/fines/{fine.id}/live", headers=admin_headers)).json()
    assert body["state"] == "unavailable"
    assert calls == []


async def test_service_refusal_and_unknown_plate_are_errors(client, session, admin_headers, monkeypatch):
    fine = await _fine(session)
    _answer(monkeypatch, lambda p: CheckResult(p, refused="сервис отклонил запрос (HTTP 403)"))
    body = (await client.get(f"/fines/{fine.id}/live", headers=admin_headers)).json()
    assert body["state"] == "error" and "403" in body["reason"]
    assert fine_live._cache == {}  # отказ не кэшируем

    _answer(monkeypatch, lambda p: CheckResult(p, payload={"currentInfo": {"success": False}}, plate_known=False))
    body = (await client.get(f"/fines/{fine.id}/live", headers=admin_headers)).json()
    assert body["state"] == "error" and "реестре" in body["reason"]


async def test_live_requires_admin_and_existing_fine(client, session, admin_headers):
    assert (await client.get("/fines/999/live", headers=admin_headers)).status_code == 404
    assert (await client.get("/fines/999/live")).status_code in (401, 403)
