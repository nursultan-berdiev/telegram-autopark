"""Раздел «Водители»: обзор карточек и фильтры истории по водителю."""
from datetime import datetime, timedelta, timezone
from itertools import count

from app.db.models import (
    Car,
    Driver,
    Fine,
    FineStatus,
    OutboundMessage,
    Payment,
    PhotoInspection,
    PhotoSchedule,
    SchedulePeriod,
)
from app.domain import photo_inspections as photo_domain
from app.domain import schedules as sched

_TG_IDS = count(5000)


def _now() -> datetime:
    return datetime.now(timezone.utc)


async def _driver(session, name, *, plate=None, active=True, selfie=None):
    car = None
    if plate:
        car = Car(plate=plate, model="Hyundai Sonata")
        session.add(car)
        await session.flush()
    drv = Driver(tg_user_id=next(_TG_IDS), full_name=name, phone="+996", inn="1",
                 car_id=car.id if car else None, active=active, selfie_file_id=selfie,
                 fired_at=None if active else _now())
    session.add(drv)
    await session.flush()
    return drv, car


async def test_driver_overview_card(session, client):
    now = _now()
    drv, car = await _driver(session, "Иванов", plate="01KG195API", selfie="tg-selfie")
    await _driver(session, "Без машины")
    fired, _ = await _driver(session, "Уволенный", active=False)
    session.add(Payment(driver_id=drv.id, car_id=car.id, amount=1500,
                        paid_at=now - timedelta(days=1)))
    session.add(Payment(driver_id=drv.id, car_id=car.id, amount=900,
                        paid_at=now - timedelta(days=8)))
    session.add(PhotoSchedule(driver_id=drv.id,
                              next_due_on=photo_domain.local_today(now) + timedelta(days=3)))
    session.add(PhotoInspection(driver_id=drv.id, car_id=car.id, front_file_id="F",
                                rear_file_id="R", interior_front_file_id="IF",
                                interior_rear_file_id="IR", created_at=now - timedelta(days=4)))
    session.add(Fine(car_id=car.id, driver_id=drv.id, issued_at=now, status=FineStatus.unpaid,
                     external_ref="u1"))
    session.add(Fine(car_id=car.id, driver_id=drv.id, issued_at=now, status=FineStatus.paid,
                     external_ref="p1"))
    await sched.set_schedule(
        session, driver_id=drv.id, period=SchedulePeriod.daily, interval_days=None,
        amount=1800.0, next_due_date=now - timedelta(days=2),
    )
    await session.commit()

    resp = await client.get("/drivers/overview")
    assert resp.status_code == 200
    cards = {c["full_name"]: c for c in resp.json()}
    assert set(cards) == {"Иванов", "Без машины"}  # уволенные — отдельным списком

    c = cards["Иванов"]
    assert c["has_selfie"] is True and c["car_plate"] == "01KG195API"
    assert c["car_model"] == "Hyundai Sonata"
    assert c["payments_count"] == 2 and float(c["total_paid"]) == 2400
    assert float(c["last_payment_amount"]) == 1500
    assert float(c["schedule_amount"]) == 1800 and c["schedule_period"]
    # Срок 2 дня назад; воскресенье в днях просрочки не считается — отсюда >= 1.
    assert c["payment_overdue_days"] >= 1 and float(c["payment_debt"]) > 0
    assert c["last_inspection_at"] is not None and c["inspection_days_left"] == 3
    assert c["unpaid_fines"] == 1

    free = cards["Без машины"]
    assert free["car_id"] is None and free["has_selfie"] is False
    assert free["schedule_amount"] is None and free["inspection_due_on"] is None
    assert free["payments_count"] == 0 and free["last_payment_at"] is None

    gone = (await client.get("/drivers/overview?active=false")).json()
    assert [g["full_name"] for g in gone] == ["Уволенный"] and gone[0]["fired_at"] is not None
    assert gone[0]["id"] == fired.id


async def test_driver_overview_auth(client):
    anon = await client.get("/drivers/overview", headers={"Authorization": ""})
    assert anon.status_code == 401


async def test_fines_and_messages_filtered_by_driver(session, admin_client):
    drv, car = await _driver(session, "Иванов", plate="01KG195API")
    other, _ = await _driver(session, "Петров", plate="01KG999API")
    session.add(Fine(car_id=car.id, driver_id=drv.id, issued_at=_now(),
                     status=FineStatus.unpaid, external_ref="a"))
    session.add(Fine(car_id=car.id, driver_id=other.id, issued_at=_now(),
                     status=FineStatus.unpaid, external_ref="b"))
    session.add(OutboundMessage(recipient_tg_user_id=drv.tg_user_id, kind="reminder", text="Ему"))
    session.add(OutboundMessage(recipient_tg_user_id=other.tg_user_id, kind="reminder",
                                text="Не ему"))
    await session.commit()

    fines = (await admin_client.get(f"/fines?driver_id={drv.id}&only_unpaid=false")).json()
    assert [f["driver_id"] for f in fines] == [drv.id]
    msgs = (await admin_client.get(f"/outbound-messages?recipient={drv.tg_user_id}")).json()
    assert [m["text"] for m in msgs] == ["Ему"]
