"""Дашборд: оплаты на сегодня и срок фотоконтроля в днях."""
from datetime import datetime, timedelta, timezone
from itertools import count

from app.db.models import Car, Driver, Payment, PaymentSchedule, PhotoSchedule, SchedulePeriod
from app.domain import photo_inspections as photo_domain

_TG_IDS = count(7000)
# 12:00 по Бишкеку: срок «сегодня в 22:00» ещё не наступил.
NOW = datetime(2026, 11, 14, 6, 0, tzinfo=timezone.utc)


async def _driver(session, name, plate, *, due=None, paid=None, active=True):
    car = Car(plate=plate, model="Sonata")
    session.add(car)
    await session.flush()
    drv = Driver(tg_user_id=next(_TG_IDS), full_name=name, phone="+996", inn="1",
                 car_id=car.id, active=active)
    session.add(drv)
    await session.flush()
    if due is not None:
        session.add(PaymentSchedule(driver_id=drv.id, period=SchedulePeriod.daily,
                                    amount=1000, paid_in_period=0, next_due_date=due))
    if paid is not None:
        session.add(Payment(driver_id=drv.id, car_id=car.id, amount=paid,
                            created_at=NOW - timedelta(hours=1)))
    return drv


async def test_today_payments_who_must_pay_and_who_paid(session, client):
    today_22 = datetime(2026, 11, 14, 16, 0, tzinfo=timezone.utc)
    await _driver(session, "Должник", "01KG001AAA", due=today_22)
    await _driver(session, "Оплатил", "01KG002AAA", due=today_22 + timedelta(days=1), paid=1000)
    await _driver(session, "Частично", "01KG003AAA", due=today_22 - timedelta(days=3), paid=500)
    await _driver(session, "Без графика", "01KG004AAA", paid=700)
    await _driver(session, "Не сегодня", "01KG005AAA", due=today_22 + timedelta(days=3))
    await _driver(session, "Уволен", "01KG006AAA", due=today_22, active=False)
    await session.commit()

    resp = await client.get("/reports/today-payments", params={"now": NOW.isoformat()})
    assert resp.status_code == 200
    rows = [(r["driver_name"], r["status"]) for r in resp.json()]
    assert rows == [
        ("Должник", "unpaid"),
        ("Частично", "partial"),
        ("Без графика", "paid"),
        ("Оплатил", "paid"),
    ]
    by_name = {r["driver_name"]: r for r in resp.json()}
    assert float(by_name["Частично"]["paid_today"]) == 500
    assert by_name["Частично"]["overdue_days"] == 3  # по календарю: срок 11.11, сейчас 14.11
    assert by_name["Без графика"]["due_at"] is None
    assert by_name["Должник"]["car_plate"] == "01KG001AAA"


async def test_photo_status_days_left(session, client):
    drv = await _driver(session, "Иванов", "01KG195API")
    due = photo_domain.local_today(datetime.now(timezone.utc)) + timedelta(days=2)
    session.add(PhotoSchedule(driver_id=drv.id, next_due_on=due))
    await session.commit()

    rows = (await client.get("/photo-inspections/status")).json()
    assert [(r["driver_name"], r["days_left"]) for r in rows] == [("Иванов", 2)]
