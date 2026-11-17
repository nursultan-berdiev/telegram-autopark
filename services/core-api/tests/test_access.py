"""Права по разделам: владелец, пользователь с частью прав, отозванный доступ."""
from __future__ import annotations

from app.db.models import AdminUser
from app.domain import cars as cars_service
from app.web import session as web_session
from tests.conftest import ADMIN_ID, CORE_TOKEN

USER = 5005  # не в ADMIN_IDS
CSRF = {"X-Requested-With": "fleet-admin"}


def _bot(tg):
    return {"Authorization": f"Bearer {CORE_TOKEN}", "X-TG-User-Id": str(tg)}


def _web(tg):
    return {"Authorization": "", "Cookie": f"{web_session.COOKIE_NAME}={web_session.issue(tg)}", **CSRF}


async def _user(session, perms, active=True):
    session.add(AdminUser(tg_user_id=USER, name="Оператор", permissions=perms, active=active))
    await session.commit()


async def test_viewer_sees_but_cannot_change(client, session):
    await _user(session, [])
    who = (await client.get("/whoami", headers=_web(USER))).json()
    assert (who["is_owner"], who["permissions"], who["name"]) == (False, [], "Оператор")
    assert (await client.get("/cars/overview", headers=_web(USER))).status_code == 200
    denied = await client.post("/cars", json={"plate": "01KG111AAA"}, headers=_web(USER))
    assert denied.status_code == 403 and "Машины" in denied.json()["detail"]


async def test_section_right_is_per_section_and_engine_is_separate(client, session):
    await _user(session, ["cars"])
    assert (await client.post("/cars", json={"plate": "01KG111AAA"}, headers=_bot(USER))).status_code == 201
    car = (await cars_service.list_cars(session))[0]
    engine = await client.post(f"/cars/{car.id}/commands", json={"type": "engine_block"}, headers=_bot(USER))
    assert engine.status_code == 403 and "Блокировка двигателя" in engine.json()["detail"]
    fines = await client.post(f"/cars/{car.id}/fines", json={"amount": "100"}, headers=_bot(USER))
    assert fines.status_code == 403


async def test_bot_sees_permissions_in_me(client, session):
    await _user(session, ["fines", "engine"])
    me = (await client.get("/me", params={"tg_id": USER})).json()
    assert (me["role"], me["permissions"], me["is_owner"]) == ("admin", ["fines", "engine"], False)
    owner = (await client.get("/me", params={"tg_id": ADMIN_ID})).json()
    assert owner["is_owner"] is True and "engine" in owner["permissions"]


async def test_disabled_user_loses_access_at_once(client, session):
    await _user(session, ["cars"], active=False)
    assert (await client.get("/whoami", headers=_web(USER))).status_code == 401
    assert (await client.post("/cars", json={"plate": "01KG111AAA"}, headers=_bot(USER))).status_code == 403
    assert (await client.get("/me", params={"tg_id": USER})).json()["role"] == "guest"


async def test_only_owner_manages_access(client, session):
    await _user(session, ["cars", "settings"])
    assert (await client.get("/admin-users", headers=_web(USER))).status_code == 403

    added = await client.post(
        "/admin-users", json={"tg_user_id": 7007, "name": "Бухгалтер", "permissions": ["payments", "bogus"]},
        headers=_web(ADMIN_ID),
    )
    assert added.status_code == 422  # неизвестный раздел
    added = await client.post(
        "/admin-users", json={"tg_user_id": 7007, "name": "Бухгалтер", "permissions": ["payments"]},
        headers=_web(ADMIN_ID),
    )
    assert added.status_code == 201
    body = added.json()
    assert [s["key"] for s in body["sections"]][:2] == ["cars", "drivers"]
    users = {u["tg_user_id"]: u for u in body["users"]}
    assert users[ADMIN_ID]["is_owner"] and users[7007]["permissions"] == ["payments"]

    changed = await client.put(
        "/admin-users/7007", json={"tg_user_id": 7007, "name": "Бухгалтер", "permissions": ["payments", "fines"], "active": False},
        headers=_web(ADMIN_ID),
    )
    u = {u["tg_user_id"]: u for u in changed.json()["users"]}[7007]
    assert (u["permissions"], u["active"]) == (["payments", "fines"], False)

    # Владельца из ADMIN_IDS не удалить и не разжаловать.
    assert (await client.delete(f"/admin-users/{ADMIN_ID}", headers=_web(ADMIN_ID))).status_code == 409
    kept = await client.put(
        f"/admin-users/{ADMIN_ID}", json={"tg_user_id": ADMIN_ID, "name": "Хозяин", "permissions": [], "active": False},
        headers=_web(ADMIN_ID),
    )
    owner = {u["tg_user_id"]: u for u in kept.json()["users"]}[ADMIN_ID]
    assert (owner["name"], owner["is_owner"], owner["active"]) == ("Хозяин", True, True)

    assert (await client.delete("/admin-users/7007", headers=_web(ADMIN_ID))).status_code == 200


async def test_legacy_schedule_forms_need_settings_right(client, session):
    await _user(session, ["cars"])
    resp = await client.post("/admin/schedules/1/run", headers=_web(USER), follow_redirects=False)
    assert resp.status_code == 403
