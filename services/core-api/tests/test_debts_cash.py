"""Долги руками админа, наличные и раздельный учёт по машинам (замечания 22.12)."""
from __future__ import annotations

import importlib.util
import json
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import select

from app.db.models import (
    AdminUser,
    AuditLog,
    Command,
    CommandStatus,
    CommandType,
    Fine,
    Invitation,
    InviteStatus,
    Payment,
    PhotoInspection,
    SchedulePeriod,
)
from app.domain import cars as cars_service
from app.domain import commands as commands_domain
from app.domain import debts
from app.domain import drivers as drivers_service
from app.domain import fines as fines_service
from app.domain import payments as pay
from app.domain import photo_inspections as photo
from app.domain import reminders as rem
from app.domain import schedules as sched
from app.errors import DomainError
from tests.conftest import CORE_TOKEN
from tests.test_overdue_enforcement import _car as _tracked_car
from tests.test_overdue_enforcement import _system_block

UTC = timezone.utc
PARK = ZoneInfo("Asia/Bishkek")


def park(day: int, hour: int = 22, month: int = 12) -> datetime:
    return datetime(2026, month, day, hour, tzinfo=PARK).astimezone(UTC)


async def _car(session, plate="01KG001AAA"):
    return await cars_service.create_car(
        session, plate=plate, model=None, photo_file_id=None, photo_path=None
    )


async def _hire(session, car, tg_id=501, name="Маматов", *, at: datetime | None = None):
    """Наём по приглашению — другого способа получить машину нет."""
    driver = await drivers_service.register_driver(
        session, tg_user_id=tg_id, full_name=name, phone="+1", inn="1",
        selfie_file_id=None, selfie_path=None, car_id=car.id,
    )
    at = at or datetime.now(UTC)
    session.add(Invitation(
        code=f"c{tg_id}-{car.id}-{at.timestamp()}", car_id=car.id, created_by=111, created_at=at,
        expires_at=at + timedelta(minutes=10), status=InviteStatus.used, used_by=tg_id,
    ))
    await session.commit()
    return driver


async def _daily(session, driver, due: datetime, amount=1800):
    return await sched.set_schedule(
        session, driver_id=driver.id, period=SchedulePeriod.daily, interval_days=None,
        amount=amount, next_due_date=due,
    )


@pytest.fixture
def adapter_ok(monkeypatch):
    async def _send(external_id: str, command: str, params=None):
        return {"status": "sent", "result": "S20,OK"}

    monkeypatch.setattr(commands_domain, "send_command", _send)


# --- срок: дата по часам парка, до 22:00 -------------------------------------


@pytest.mark.parametrize("sent", [
    "2027-01-05T00:00:00+00:00",  # прежний бот: полночь UTC
    "2027-01-05T22:00:00+06:00",  # админка
    "2027-01-05T00:30:00+06:00",  # ночь по Бишкеку: в UTC ещё 4-е число
])
async def test_put_schedule_keeps_date_and_sets_22(session, admin_client, sent):
    driver = await _hire(session, await _car(session))
    resp = await admin_client.put(f"/drivers/{driver.id}/schedule", json={
        "period": "daily", "amount": "1800", "next_due_date": sent,
    })
    due = datetime.fromisoformat(resp.json()["schedule"]["next_due_date"])
    assert due.astimezone(PARK) == datetime(2027, 1, 5, 22, tzinfo=PARK)


async def test_moving_only_date_keeps_partial_payment(session):
    driver = await _hire(session, await _car(session))
    schedule = await _daily(session, driver, park(21))
    epoch = schedule.epoch_at
    await sched.apply_payment(session, schedule, 500)

    await _daily(session, driver, park(23))
    assert float(schedule.paid_in_period) == 500 and schedule.epoch_at == epoch

    await _daily(session, driver, park(23), amount=2000)  # условия новые — счёт заново
    assert float(schedule.paid_in_period) == 0


async def test_reminders_for_22_due(session):
    """Утром в день срока — «сегодня срок», на следующее утро — просрочка."""
    driver = await _hire(session, await _car(session))
    schedule = await _daily(session, driver, park(22))
    await sched.apply_payment(session, schedule, 500)

    today = (await rem.collect(session, park(22, 9), "Asia/Bishkek")).reminders[0]
    assert today.kind == rem.KIND_DUE_TODAY and "К оплате: 1300.00" in today.text
    warned = await rem.collect_overdue_warning(
        session, park(22, 21) + timedelta(minutes=45), "Asia/Bishkek", lead_minutes=15
    )
    assert len(warned) == 1

    after = (await rem.collect(session, park(23, 9), "Asia/Bishkek")).reminders[0]
    assert after.kind == rem.KIND_OVERDUE and "Просрочка 1 дн." in after.text


async def test_returned_driver_has_no_old_debt(session, admin_client):
    """График остановлен увольнением: у вернувшегося водителя старого долга нет."""
    first, second = await _car(session), await _car(session, "01KG002AAA")
    driver = await _hire(session, first)
    await _daily(session, driver, park(1, month=10))
    await drivers_service.fire_driver(session, driver)
    await _hire(session, second)
    body = (await admin_client.get(f"/drivers/{driver.id}/schedule")).json()
    assert body["schedule"]["active"] is False and body["status"] is None


# --- «Отложить» и «Долга нет» ------------------------------------------------


async def test_postpone_writes_off_days_and_keeps_partial(session):
    driver = await _hire(session, await _car(session))
    schedule = await _daily(session, driver, park(18))  # пт; сб 19, вс 20 — выходной, пн 21
    await sched.apply_payment(session, schedule, 500)

    change = await debts.move_due(session, driver.id, due_on=date(2026, 12, 24), now=park(22, 12))

    assert change.before.debt_dates == [date(2026, 12, 18), date(2026, 12, 19), date(2026, 12, 21)]
    assert float(change.before.debt_now) == 1300 + 1800 * 2
    assert change.after.next_due_date == park(24) and not change.after.is_overdue
    assert float(change.after.paid_in_period) == 500 and float(change.after.remaining_current) == 1300


async def test_clear_debt_moves_to_nearest_open_due(session):
    driver = await _hire(session, await _car(session))
    await _daily(session, driver, park(19))
    before_deadline = await debts.move_due(session, driver.id, due_on=None, now=park(22, 12))
    assert before_deadline.after.next_due_date == park(22)  # сегодняшний ещё не наступил

    with pytest.raises(DomainError):  # второе нажатие: долга уже нет
        await debts.move_due(session, driver.id, due_on=None, now=park(22, 12))

    late = await debts.move_due(session, driver.id, due_on=None, now=park(22, 23))
    assert late.after.next_due_date == park(23)


@pytest.mark.parametrize("due_on", [date(2026, 12, 21), date(2026, 12, 23), date(2027, 6, 1)])
async def test_postpone_only_forward_and_not_too_far(session, due_on):
    driver = await _hire(session, await _car(session))
    await _daily(session, driver, park(23))
    with pytest.raises(DomainError) as exc:
        await debts.move_due(session, driver.id, due_on=due_on, now=park(22, 12))
    assert exc.value.status_code == 422


async def test_postpone_api_unblocks_engine_and_logs_who_and_how_much(client, session, adapter_ok):
    car, tracker = await _tracked_car(session, engine_blocked=True)
    driver = await _hire(session, car)
    now = datetime.now(UTC)
    await _daily(session, driver, sched.due_moment(now - timedelta(days=3)))
    await _system_block(session, car, tracker, status=CommandStatus.acked)
    session.add(AdminUser(tg_user_id=6006, permissions=["cars"]))
    await session.commit()
    url = f"/drivers/{driver.id}/schedule/postpone"
    body = {"due_on": (now.astimezone(PARK).date() + timedelta(days=3)).isoformat()}

    def bot(tg):
        return {"Authorization": f"Bearer {CORE_TOKEN}", "X-TG-User-Id": str(tg)}

    assert (await client.post(url, json=body, headers=bot(6006))).status_code == 403
    done = await client.post(url, json=body, headers=bot(111))
    assert done.status_code == 200, done.text
    assert done.json()["engine"] == "unblocked"
    assert await session.scalar(select(Command.id).where(Command.type == CommandType.engine_resume))

    row = await session.scalar(select(AuditLog).order_by(AuditLog.id.desc()))
    assert row.actor_tg_user_id == 111 and row.path.endswith("/schedule/postpone")
    assert float(row.params["written_off"]) == float(done.json()["before"]["debt_now"]) > 0
    assert row.params["due_from"] < row.params["due_to"]


# --- наличные ----------------------------------------------------------------


async def test_cash_counts_like_receipt_and_can_be_removed(session, admin_client):
    car = await _car(session)
    driver = await _hire(session, car)
    tomorrow = sched.due_moment(datetime.now(UTC) + timedelta(days=1))
    await _daily(session, driver, tomorrow)

    added = await admin_client.post(
        f"/drivers/{driver.id}/payments/cash", json={"amount": "2300", "note": " отдал лично "}
    )
    assert added.status_code == 201, added.text
    payment = added.json()["payment"]
    assert (payment["receipt_kind"], payment["created_by"], payment["car_id"], payment["note"]) == (
        "cash", 111, car.id, "отдал лично",
    )
    assert float(added.json()["after"]["paid_in_period"]) == 500
    assert added.json()["after"]["next_due_date"] > added.json()["before"]["next_due_date"]
    listed = (await admin_client.get(f"/payments/{payment['id']}")).json()
    assert listed["recognized_amount"] is None and listed["in_current_schedule"] is True

    removed = await admin_client.delete(f"/payments/{payment['id']}")
    assert removed.status_code == 200
    assert removed.json()["after"]["next_due_date"] == added.json()["before"]["next_due_date"]
    assert float(removed.json()["after"]["paid_in_period"]) == 0
    assert (await admin_client.get(f"/payments/{payment['id']}")).status_code == 404


async def test_cash_checks_and_receipts_are_not_deletable(session, admin_client):
    driver = await _hire(session, await _car(session))
    url = f"/drivers/{driver.id}/payments/cash"
    future = (datetime.now(UTC) + timedelta(days=1)).isoformat()
    assert (await admin_client.post(url, json={"amount": "0"})).status_code == 422
    assert (await admin_client.post(url, json={"amount": "10", "paid_at": future})).status_code == 422

    receipt = Payment(driver_id=driver.id, amount=100)
    session.add(receipt)
    await session.commit()
    assert (await admin_client.delete(f"/payments/{receipt.id}")).status_code == 409


async def test_cash_from_fired_driver_goes_to_his_last_car(session, admin_client):
    car = await _car(session)
    driver = await _hire(session, car)
    session.add(Payment(driver_id=driver.id, car_id=car.id, amount=100))
    await drivers_service.fire_driver(session, driver)
    resp = await admin_client.post(f"/drivers/{driver.id}/payments/cash", json={"amount": "900"})
    assert resp.status_code == 201 and resp.json()["payment"]["car_id"] == car.id


# --- раздельно по машинам ----------------------------------------------------


async def test_payments_are_split_by_car(session, admin_client):
    old, new = await _car(session, "01KG195API"), await _car(session, "01KG637APR")
    driver = await _hire(session, old)
    session.add_all([Payment(driver_id=driver.id, car_id=old.id, amount=1800) for _ in range(2)])
    await drivers_service.fire_driver(session, driver)
    await _hire(session, new)

    rows = (await admin_client.get("/reports/by-driver")).json()
    assert [(r["car_plate"], r["is_current"], r["payments_count"], float(r["total"])) for r in rows] == [
        ("01KG637APR", True, 0, 0), ("01KG195API", False, 2, 3600),
    ]
    stats = (await admin_client.get(f"/drivers/{driver.id}")).json()["stats"]
    assert stats["payments_count"] == 2 and float(stats["total_paid"]) == 3600
    assert [c["car_plate"] for c in stats["by_car"]] == ["01KG637APR", "01KG195API"]
    # «Последняя оплата» — за нынешнюю машину, а не за прежнюю.
    assert driver.id not in await pay.last_by_driver(session)


async def test_last_inspection_is_of_current_car(session):
    old, new = await _car(session, "01KG195API"), await _car(session, "01KG637APR")
    driver = await _hire(session, old)
    session.add(PhotoInspection(
        driver_id=driver.id, car_id=old.id, front_file_id="F", rear_file_id="R",
        interior_front_file_id="IF", interior_rear_file_id="IR", has_issues=False,
    ))
    await session.commit()
    now = datetime.now(UTC)
    assert (await photo.statuses(session, now))[0].last_inspection_id is not None
    await drivers_service.fire_driver(session, driver)
    await _hire(session, new)
    assert (await photo.statuses(session, now))[0].last_inspection_id is None
    assert driver.id not in await photo.last_by_driver(session)


async def test_fines_belong_to_who_drove_then(session, client):
    car = await _car(session)
    first = await _hire(session, car, 501, "Прежний", at=park(1, month=9))
    first.fired_at = park(1, month=11)
    first.active, first.car_id = False, None
    second = await _hire(session, car, 502, "Новый", at=park(10, month=11))

    rows = [
        fines_service.FineImportRow(plate=car.plate, external_ref=ref, issued_at=at)
        for ref, at in [
            ("before", park(1, month=8)), ("first", park(5, month=10)),
            ("gap", park(5, month=11)), ("second", park(1)),
        ]
    ]
    await fines_service.import_fines(session, rows, source="tolom")
    got = {f.external_ref: f.driver_id for f in await session.scalars(select(Fine))}
    assert got == {"before": None, "first": first.id, "gap": None, "second": second.id}

    mine = (await client.get(f"/drivers/{second.id}/fines")).json()
    assert [f["external_ref"] for f in mine] == ["second"]
    await fines_service.pay_fine(session, mine[0]["id"])
    assert (await client.get(f"/drivers/{second.id}/fines")).json() == []


# --- перенос данных ----------------------------------------------------------


def _migration():
    path = Path(__file__).resolve().parent.parent / "alembic/versions/0033_debts_cash.py"
    spec = importlib.util.spec_from_file_location("m0033", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_migration_shifts_only_untouched_receipt_time():
    m = _migration()
    raw = json.dumps({"paid_at": "2026-12-20T14:30:00"})
    stored = datetime(2026, 12, 20, 14, 30, tzinfo=UTC)
    fixed = m.corrected_paid_at(raw, stored)
    assert fixed == datetime(2026, 12, 20, 8, 30, tzinfo=UTC)
    assert m.corrected_paid_at(raw, fixed) is None  # повтор и ручная правка — не трогаем
    assert m.corrected_paid_at(json.dumps({"paid_at": "2026-12-20T14:30:00+06:00"}), fixed) is None
    assert m.corrected_paid_at(None, stored) is None and m.corrected_paid_at("[]", stored) is None


def test_migration_due_is_22_of_same_day():
    m = _migration()
    assert m.due_at_22(datetime(2026, 12, 23, tzinfo=UTC)) == park(23)
    assert m.due_at_22(park(23)) == park(23)
