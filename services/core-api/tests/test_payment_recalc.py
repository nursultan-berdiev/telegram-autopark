"""Правка оплаты по чеку и «Пересчитать»: график, просрочка и блокировка.

Сценарий владельца: чек распознан как 1800, а заплатили 180 (и наоборот).
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest
from sqlalchemy import select

from app.db.models import (
    AdminUser,
    CarState,
    Command,
    CommandSource,
    CommandStatus,
    CommandType,
    Payment,
    SchedulePeriod,
)
from app.domain import commands as commands_domain
from app.domain import engine_enforcement as enforcement
from app.domain import payment_edits
from app.domain import schedules as sched
from tests.conftest import CORE_TOKEN
from tests.test_overdue_enforcement import NOW, _car, _driver, _open_types, _system_block

ADMIN = 111


@pytest.fixture(autouse=True)
def adapter_ok(monkeypatch):
    sent: list[tuple[str, str]] = []

    async def _send(external_id: str, command: str, params=None):
        sent.append((external_id, command))
        return {"status": "sent", "result": "S20,OK"}

    monkeypatch.setattr(commands_domain, "send_command", _send)
    return sent


async def _overdue_driver(session):
    """Должник со вчерашним сроком (1800 в день) и сработавшей блокировкой за неоплату."""
    car, tracker = await _car(session, engine_blocked=True)
    driver = await _driver(session, car.id, tg_user_id=8801, overdue=True)
    schedule = await sched.get_schedule(session, driver.id)
    schedule.epoch_at = NOW - timedelta(days=3)  # условия заданы до оплаты
    # Срок вчера вечером: одна полная оплата переносит его на сегодняшний вечер.
    schedule.next_due_date = NOW - timedelta(hours=20)
    await session.commit()
    block = await _system_block(session, car, tracker, status=CommandStatus.acked)
    block.created_at = block.updated_at = NOW - timedelta(hours=14)  # сработала вчера в 22:00
    await session.commit()
    return car, tracker, driver, schedule


async def _pay(session, driver, schedule, amount):
    """Как POST /payments: запись оплаты и сразу применение к графику."""
    payment = Payment(driver_id=driver.id, car_id=driver.car_id, amount=amount, created_at=NOW - timedelta(hours=1))
    session.add(payment)
    await sched.apply_payment(session, schedule, amount, commit=False)
    await session.commit()
    return payment


async def _unblocked_by_payment(session, car):
    # Автоматика после оплаты: «долга нет» → двигатель разблокирован.
    assert await enforcement.release_if_paid(session, car_id=car.id, now=NOW) is enforcement.ReleaseOutcome.unblocked
    await session.commit()
    state = await session.scalar(select(CarState).where(CarState.car_id == car.id))
    state.engine_blocked = False  # телеметрия подтвердила разблокировку
    resume = await session.scalar(select(Command).where(Command.type == CommandType.engine_resume))
    resume.status = CommandStatus.acked
    await session.commit()


async def test_1800_recorded_but_180_paid_brings_back_debt_and_block(session, adapter_ok):
    car, _, driver, schedule = await _overdue_driver(session)
    payment = await _pay(session, driver, schedule, 1800)
    assert not sched.schedule_status(schedule, NOW).is_overdue
    await _unblocked_by_payment(session, car)

    # Админ сверил чек: на самом деле 180.
    edited = await payment_edits.edit_payment(session, payment.id, fields={"amount": "180"}, actor=ADMIN, now=NOW)
    assert (Decimal(edited.amount), Decimal(edited.original_amount), Decimal(edited.applied_amount)) == (180, 1800, 1800)
    # До «Пересчитать» график прежний — правка ждёт.
    assert not sched.schedule_status(schedule, NOW).is_overdue
    assert await payment_edits.pending_count(session, driver.id) == 1

    result = await payment_edits.recalculate(session, driver.id, now=NOW)
    assert (result.applied, result.outside, result.delta) == (1, 0, Decimal("-1620.00"))
    assert result.before is not None and not result.before.is_overdue
    assert result.after is not None and result.after.is_overdue
    assert result.after.debt_now == Decimal("1620.00")  # 1800 за период минус реально внесённые 180
    assert result.engine == "armed"  # блокировка снова взведена
    armed = await session.scalar(select(Command).where(Command.status == CommandStatus.armed))
    assert armed is not None and armed.source == CommandSource.overdue and armed.type == CommandType.engine_stop
    assert await payment_edits.pending_count(session, driver.id) == 0


async def test_180_recorded_but_1800_paid_clears_debt_and_unblocks(session, adapter_ok):
    car, _, driver, schedule = await _overdue_driver(session)
    payment = await _pay(session, driver, schedule, 180)
    assert sched.schedule_status(schedule, NOW).is_overdue  # 180 из 1800 — долг остался, блок стоит

    await payment_edits.edit_payment(session, payment.id, fields={"amount": "1800"}, actor=ADMIN, now=NOW)
    result = await payment_edits.recalculate(session, driver.id, now=NOW)

    assert result.before is not None and result.before.is_overdue
    assert result.after is not None and not result.after.is_overdue and result.after.debt_now == 0
    assert result.engine == "unblocked"
    assert ("9175358042", "engine_resume") in adapter_ok
    assert "overdue_unblock" in await _open_types(session)


async def test_payment_before_schedule_reset_does_not_move_schedule(session):
    car, _, driver, schedule = await _overdue_driver(session)
    payment = await _pay(session, driver, schedule, 1800)
    # Потом условия задали заново — прошлые оплаты на новый график не влияют.
    schedule.epoch_at = NOW
    due_before = sched.schedule_status(schedule, NOW).next_due_date
    await session.commit()

    await payment_edits.edit_payment(session, payment.id, fields={"amount": "180"}, actor=ADMIN, now=NOW)
    result = await payment_edits.recalculate(session, driver.id, now=NOW)
    assert (result.applied, result.outside, result.delta) == (0, 1, 0)
    assert result.after.next_due_date == due_before


async def test_edit_back_to_applied_amount_needs_no_recalc(session):
    _, _, driver, schedule = await _overdue_driver(session)
    payment = await _pay(session, driver, schedule, 1800)
    await payment_edits.edit_payment(session, payment.id, fields={"amount": "180"}, actor=ADMIN, now=NOW)
    back = await payment_edits.edit_payment(session, payment.id, fields={"amount": "1800"}, actor=ADMIN, now=NOW)
    assert back.applied_amount is None and Decimal(back.original_amount) == 1800


@pytest.mark.parametrize("period,interval", [
    (SchedulePeriod.daily, None), (SchedulePeriod.custom, 3), (SchedulePeriod.weekly, None),
])
def test_retreat_is_inverse_of_advance(period, interval):
    # Каждый день двух недель, включая воскресенья: шаг назад и снова вперёд — тот же срок.
    start = datetime(2026, 11, 1, 16, 0, tzinfo=timezone.utc)
    for k in range(14):
        d = sched.advance_due_date(start + timedelta(days=k), period, interval)
        back = sched.retreat_due_date(d, period, interval)
        assert sched.advance_due_date(back, period, interval) == d


async def test_api_edit_and_recalculate_need_payments_right(client, session):
    _, _, driver, schedule = await _overdue_driver(session)
    payment = await _pay(session, driver, schedule, 1800)
    session.add(AdminUser(tg_user_id=6006, permissions=["cars"]))
    await session.commit()

    def bot(tg):
        return {"Authorization": f"Bearer {CORE_TOKEN}", "X-TG-User-Id": str(tg)}

    denied = await client.patch(f"/payments/{payment.id}", json={"amount": "180"}, headers=bot(6006))
    assert denied.status_code == 403 and "Оплаты" in denied.json()["detail"]

    edited = await client.patch(f"/payments/{payment.id}", json={"amount": "180"}, headers=bot(ADMIN))
    body = edited.json()
    assert edited.status_code == 200
    assert (body["needs_recalc"], float(body["original_amount"]), body["in_current_schedule"]) == (True, 1800, True)
    pending = (await client.get("/payments", params={"pending": "true"})).json()
    assert [p["id"] for p in pending] == [payment.id]
    bad = await client.patch(f"/payments/{payment.id}", json={"amount": "0"}, headers=bot(ADMIN))
    assert bad.status_code == 422

    assert (await client.post(f"/drivers/{driver.id}/recalculate", headers=bot(6006))).status_code == 403
    done = await client.post(f"/drivers/{driver.id}/recalculate", headers=bot(ADMIN))
    assert done.status_code == 200
    assert done.json()["applied"] == 1 and done.json()["engine_text"]
    assert (await client.get("/payments", params={"pending": "true"})).json() == []
