"""Сверка одного штрафа с tolom.kg на момент открытия его карточки.

Только чтение: в БД ничего не пишем. Обновлять базу — работа плановой проверки
(tasks/fines_tolom.py); если бы это делал просмотр карточки, данные менялись бы
от того, что кто-то открыл страницу.

Фото и видео фиксации, камеру, скорость tolom не отдаёт вовсе: проверено
15.11.2026 — в ответе by-plate таких полей нет, у портала нет и методов для
них. Сверх базы он даёт только состояние штрафа на сейчас и данные машины из
реестра; их и показываем.
"""
from __future__ import annotations

import asyncio
import time
from datetime import datetime, timezone
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.domain import fines as fines_domain
from app.fines_sources import CheckResult
from app.tolom import client as tolom_client
from app.tolom.parser import expected_counts, parse_violations
from contracts import FineLiveDTO

# Источники, чьи номера постановлений совпадают с номерами tolom.
LIVE_SOURCES = ("tolom", "carcheck")
# Повторное открытие той же карточки не должно каждый раз ходить в госсервис.
CACHE_TTL_SECONDS = 300
_cache: dict[str, tuple[float, datetime, CheckResult]] = {}


def _check(plate: str) -> CheckResult:
    with tolom_client.open_session() as session:
        return session.check(plate)


async def _fetch(plate: str) -> tuple[datetime, CheckResult]:
    hit = _cache.get(plate)
    if hit and time.monotonic() - hit[0] < CACHE_TTL_SECONDS:
        return hit[1], hit[2]
    # Клиент синхронный (его же гоняет воркер) — уводим из цикла событий.
    result = await asyncio.to_thread(_check, plate)
    checked_at = datetime.now(timezone.utc)
    if result.ok:
        _cache[plate] = (time.monotonic(), checked_at, result)
    return checked_at, result


def _vehicle(payload: Any) -> dict[str, str | None]:
    info = payload.get("currentInfo") if isinstance(payload, dict) else None
    data = info.get("data") if isinstance(info, dict) else None
    data = data if isinstance(data, dict) else {}

    def text(key: str) -> str | None:
        value = data.get(key)
        return str(value).strip() or None if value not in (None, "") else None

    return {
        "vehicle_brand": text("brand"),
        "vehicle_model": text("model"),
        "vehicle_year": text("year"),
        "vehicle_color": text("color"),
    }


async def live(session: AsyncSession, fine_id: int) -> FineLiveDTO | None:
    """None — штрафа нет в базе."""
    found = await fines_domain.get_fine_with_plate(session, fine_id)
    if found is None:
        return None
    fine, plate = found
    if fine.source not in LIVE_SOURCES or not fine.external_ref:
        return FineLiveDTO(state="unavailable", reason="штраф заведён вручную — в tolom.kg сверять не с чем")

    checked_at, result = await _fetch(plate)
    if result.refused or result.error:
        return FineLiveDTO(
            state="error", checked_at=checked_at,
            reason=f"tolom.kg не ответил: {result.refused or result.error}",
        )
    if not result.plate_known:
        return FineLiveDTO(state="error", checked_at=checked_at, reason=f"номера {plate} нет в реестре tolom.kg")

    vehicle = _vehicle(result.payload)
    parsed, unparsed = parse_violations(result.payload)
    match = next((v for v in parsed if v.external_ref == fine.external_ref), None)
    if match is None:
        # «Нет в ответе» значит «оплачен», только если сервис сам насчитал
        # ровно столько, сколько мы разобрали: иначе штраф мог лечь туда, куда
        # разбор не смотрит.
        complete = expected_counts(result.payload) in (None, len(parsed) + len(unparsed)) and not unparsed
        return FineLiveDTO(
            state="missing" if complete else "unknown",
            checked_at=checked_at,
            reason=None if complete else "ответ tolom.kg разобран не полностью",
            **vehicle,
        )
    return FineLiveDTO(
        state="listed",
        checked_at=checked_at,
        amount=match.amount,
        amount_to_pay=match.amount_to_pay,
        discount_days_left=match.discount_days_left,
        delivery_date=match.delivery_date,
        place=match.place,
        article=match.article,
        violation_title=match.violation_title,
        protocol_kind=match.protocol_kind,
        payment_code=match.payment_code,
        **vehicle,
    )
