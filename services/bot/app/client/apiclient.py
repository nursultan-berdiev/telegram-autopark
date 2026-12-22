"""HTTP-клиент к core-api: единственный способ боту получить данные.

Прямого доступа к БД у бота больше нет — вся доменная логика за HTTP.
"""
from __future__ import annotations

import logging
from datetime import date, datetime
from decimal import Decimal
from typing import Any

import httpx

from app.config import settings

log = logging.getLogger(__name__)

_HUMAN_BY_STATUS = {
    401: "Нет доступа к серверу (проверьте токен).",
    403: "Действие доступно только администратору.",
    404: "Не найдено.",
    409: "Действие невозможно.",
    422: "Некорректные данные.",
}


class ApiError(Exception):
    """Ошибка API с человеческим текстом для показа пользователю."""

    def __init__(self, status_code: int, detail: str | None = None) -> None:
        self.status_code = status_code
        self.detail = detail or _HUMAN_BY_STATUS.get(status_code, "Ошибка сервера.")
        super().__init__(f"{status_code}: {self.detail}")

    @property
    def human(self) -> str:
        return self.detail


def _json_ready(value: Any) -> Any:
    """Decimal и datetime не сериализуются json'ом по умолчанию."""
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, dict):
        return {k: _json_ready(v) for k, v in value.items() if v is not None}
    if isinstance(value, (list, tuple)):
        return [_json_ready(v) for v in value]
    return value


class ApiClient:
    def __init__(self, base_url: str | None = None, token: str | None = None) -> None:
        self._base_url = (base_url or settings.core_api_url).rstrip("/")
        self._token = token or settings.core_api_token
        self._client: httpx.AsyncClient | None = None

    async def _http(self) -> httpx.AsyncClient:
        if self._client is None:
            self._client = httpx.AsyncClient(
                base_url=self._base_url,
                headers={"Authorization": f"Bearer {self._token}"},
                timeout=settings.api_timeout_seconds,
            )
        return self._client

    async def aclose(self) -> None:
        if self._client is not None:
            await self._client.aclose()
            self._client = None

    async def _actor_request(
        self,
        method: str,
        path: str,
        *,
        tg_id: int,
        params: dict | None = None,
        json: Any = None,
        files: Any = None,
    ) -> Any:
        """Запрос от имени человека: актор обязателен на уровне сигнатуры.

        core-api проверяет админа по `X-TG-User-Id` на каждом изменяющем
        маршруте, и забытый заголовок означает 403 и молча неработающую
        кнопку. Отдельная обёртка без значения по умолчанию делает пропуск
        ошибкой типов, а не находкой в проде.
        """
        return await self._request(
            method, path, params=params, json=json, files=files, tg_id=tg_id
        )

    async def _request(
        self,
        method: str,
        path: str,
        *,
        params: dict | None = None,
        json: Any = None,
        files: Any = None,
        tg_id: int | None = None,
    ) -> Any:
        client = await self._http()
        headers = {"X-TG-User-Id": str(tg_id)} if tg_id is not None else None
        try:
            response = await client.request(
                method,
                path,
                params=_json_ready(params) if params else None,
                json=_json_ready(json) if json is not None else None,
                files=files,
                headers=headers,
            )
        except httpx.HTTPError as exc:
            log.warning("core-api недоступен: %s", exc)
            raise ApiError(503, "Сервер недоступен, попробуйте позже.") from exc

        if response.status_code >= 400:
            detail = None
            try:
                detail = response.json().get("detail")
            except Exception:  # noqa: BLE001 — тело может быть не json
                detail = None
            raise ApiError(response.status_code, detail)
        if response.status_code == 204 or not response.content:
            return None
        return response.json()

    # --- Роли ----------------------------------------------------------------
    async def me(self, tg_id: int) -> dict:
        return await self._request("GET", "/me", params={"tg_id": tg_id})

    # --- Машины --------------------------------------------------------------
    async def cars(self, *, free: bool = False) -> list[dict]:
        return await self._request("GET", "/cars", params={"free": 1} if free else None)

    async def car(self, car_id: int) -> dict:
        return await self._request("GET", f"/cars/{car_id}")

    async def create_car(
        self,
        *,
        tg_id: int,
        plate: str,
        model: str | None = None,
        photo_file_id: str | None = None,
        photo_path: str | None = None,
    ) -> dict:
        return await self._actor_request(
            "POST",
            "/cars",
            json={
                "plate": plate,
                "model": model,
                "photo_file_id": photo_file_id,
                "photo_path": photo_path,
            },
            tg_id=tg_id,
        )

    async def delete_car(self, car_id: int, *, tg_id: int) -> None:
        await self._actor_request("DELETE", f"/cars/{car_id}", tg_id=tg_id)

    # --- Водители ------------------------------------------------------------
    async def drivers(self, *, active: bool = True) -> list[dict]:
        return await self._request("GET", "/drivers", params={"active": int(active)})

    async def driver(self, driver_id: int) -> dict:
        return await self._request("GET", f"/drivers/{driver_id}")

    async def register_driver(self, **payload: Any) -> dict:
        return await self._request("POST", "/drivers/register", json=payload)

    async def fire_driver(self, driver_id: int, *, tg_id: int) -> dict:
        return await self._actor_request(
            "POST", f"/drivers/{driver_id}/fire", tg_id=tg_id
        )

    async def add_my_document(
        self, tg_id: int, kind: str, file_id: str, file_kind: str = "photo"
    ) -> dict:
        return await self._actor_request(
            "POST",
            "/drivers/me/documents",
            json={"kind": kind, "file_id": file_id, "file_kind": file_kind},
            tg_id=tg_id,
        )

    async def my_documents(self, tg_id: int) -> list[dict]:
        return await self._actor_request("GET", "/drivers/me/documents", tg_id=tg_id)

    # --- Приглашения ---------------------------------------------------------
    async def create_invitation(self, car_id: int, *, tg_id: int) -> dict:
        # В теле поле называется по-доменному (кто выдал приглашение), но для
        # клиента это тот же актор: два имени у одного значения — причина, по
        # которой пропуск заголовка искали глазами.
        return await self._actor_request(
            "POST",
            "/invitations",
            json={"car_id": car_id, "created_by": tg_id},
            tg_id=tg_id,
        )

    async def resolve_invitation(self, code: str) -> dict:
        return await self._request("GET", "/invitations/resolve", params={"code": code})

    # --- Графики -------------------------------------------------------------
    async def get_schedule(self, driver_id: int) -> dict:
        return await self._request("GET", f"/drivers/{driver_id}/schedule")

    async def set_schedule(
        self,
        driver_id: int,
        *,
        tg_id: int,
        period: str,
        amount: Decimal,
        next_due_date: datetime,
        interval_days: int | None = None,
    ) -> dict:
        return await self._actor_request(
            "PUT",
            f"/drivers/{driver_id}/schedule",
            json={
                "period": period,
                "amount": amount,
                "next_due_date": next_due_date,
                "interval_days": interval_days,
            },
            tg_id=tg_id,
        )

    # --- Платежи -------------------------------------------------------------
    async def recognize_receipt(
        self, data: bytes, media_type: str, filename: str = "receipt"
    ) -> dict:
        return await self._request(
            "POST",
            "/payments/recognize",
            files={"file": (filename, data, media_type)},
        )

    async def create_payment(self, **payload: Any) -> dict:
        return await self._request("POST", "/payments", json=payload)

    async def payments(self, driver_id: int) -> list[dict]:
        return await self._request("GET", f"/drivers/{driver_id}/payments")

    async def admin_login_link(self, *, tg_id: int) -> dict:
        return await self._actor_request("POST", "/admin/login-link", tg_id=tg_id)

    # --- Отчёты и ассистент --------------------------------------------------
    async def report_cars_drivers(self) -> list[dict]:
        return await self._request("GET", "/reports/cars-drivers")

    async def report_upcoming(self, days: int = 7) -> list[dict]:
        return await self._request("GET", "/reports/upcoming", params={"days": days})

    async def report_by_driver(self) -> list[dict]:
        return await self._request("GET", "/reports/by-driver")

    async def report_by_car(self) -> list[dict]:
        return await self._request("GET", "/reports/by-car")

    async def assistant_query(
        self, question: str, *, tg_id: int, history: list[dict] | None = None
    ) -> dict:
        # Админ-действие (сервер под require_admin_actor) — актор обязателен,
        # иначе 403: шлём X-TG-User-Id через actor-обёртку. history — реплики
        # текущего разговора [{role, text}], чтобы модель держала контекст.
        return await self._actor_request(
            "POST",
            "/assistant/query",
            tg_id=tg_id,
            json={"question": question, "history": history or []},
        )

    # --- Объявления ----------------------------------------------------------
    async def announcements(self, limit: int = 50) -> list[dict]:
        return await self._request("GET", "/announcements", params={"limit": limit})

    async def announcement(self, announcement_id: int) -> dict:
        return await self._request("GET", f"/announcements/{announcement_id}")

    async def publish_announcement(self, *, text: str, tg_id: int) -> dict:
        return await self._actor_request(
            "POST", "/announcements", json={"text": text}, tg_id=tg_id
        )

    async def delete_announcement(self, announcement_id: int, *, tg_id: int) -> None:
        await self._actor_request(
            "DELETE", f"/announcements/{announcement_id}", tg_id=tg_id
        )

    # --- Документы -----------------------------------------------------------
    async def car_documents(self, car_id: int) -> list[dict]:
        return await self._request("GET", f"/cars/{car_id}/documents")

    async def common_documents(self) -> list[dict]:
        return await self._request("GET", "/documents/common")

    async def document(self, document_id: int) -> dict:
        return await self._request("GET", f"/documents/{document_id}")

    async def add_document(
        self,
        *,
        tg_id: int,
        car_id: int | None,
        title: str,
        file_id: str,
        file_kind: str,
        file_name: str | None = None,
        file_size: int | None = None,
    ) -> dict:
        return await self._actor_request(
            "POST",
            "/documents",
            json={
                "car_id": car_id,
                "title": title,
                "file_id": file_id,
                "file_kind": file_kind,
                "file_name": file_name,
                "file_size": file_size,
            },
            tg_id=tg_id,
        )

    async def delete_document(self, document_id: int, *, tg_id: int) -> None:
        await self._actor_request("DELETE", f"/documents/{document_id}", tg_id=tg_id)

    # --- Фотоконтроль --------------------------------------------------------
    async def submit_photo_inspection(
        self,
        *,
        tg_id: int,
        front_file_id: str,
        left_file_id: str,
        rear_file_id: str,
        right_file_id: str,
        interior_front_file_id: str,
        interior_rear_file_id: str,
        has_issues: bool,
        comment: str | None = None,
    ) -> dict:
        # Актор — сам водитель: core-api по нему находит водителя и его машину.
        return await self._actor_request(
            "POST",
            "/photo-inspections",
            json={
                "front_file_id": front_file_id,
                "left_file_id": left_file_id,
                "rear_file_id": rear_file_id,
                "right_file_id": right_file_id,
                "interior_front_file_id": interior_front_file_id,
                "interior_rear_file_id": interior_rear_file_id,
                "has_issues": has_issues,
                "comment": comment,
            },
            tg_id=tg_id,
        )

    async def photo_statuses(self) -> list[dict]:
        return await self._request("GET", "/photo-inspections/status")

    async def driver_photo_status(self, driver_id: int) -> dict:
        return await self._request("GET", f"/drivers/{driver_id}/photo-status")

    async def photo_inspections(self, driver_id: int, limit: int = 10) -> list[dict]:
        return await self._request(
            "GET", f"/drivers/{driver_id}/photo-inspections", params={"limit": limit}
        )

    async def photo_inspection(self, inspection_id: int) -> dict:
        return await self._request("GET", f"/photo-inspections/{inspection_id}")

    # --- Очередь исходящих (бот шлёт, core-api/celery пишут) ------------------
    async def outbox_pending(self) -> list[dict]:
        """Неотправленные сообщения из очереди (recipient_tg_user_id, text, kind)."""
        return await self._request("GET", "/outbox/pending")

    async def outbox_sent(self, message_id: int) -> None:
        await self._request("POST", f"/outbox/{message_id}/sent")

    async def outbox_failed(self, message_id: int, *, permanent: bool = False) -> None:
        params = {"permanent": "true"} if permanent else None
        await self._request("POST", f"/outbox/{message_id}/failed", params=params)

    # --- Телеметрия и трекеры ------------------------------------------------
    async def car_state(self, car_id: int) -> dict:
        return await self._request("GET", f"/cars/{car_id}/state")

    async def car_telemetry(
        self,
        car_id: int,
        *,
        since: datetime | None = None,
        until: datetime | None = None,
        limit: int = 100,
    ) -> list[dict]:
        params: dict = {"limit": limit}
        if since is not None:
            params["from"] = since
        if until is not None:
            params["to"] = until
        return await self._request("GET", f"/cars/{car_id}/telemetry", params=params)

    async def get_tracker(self, car_id: int) -> dict | None:
        return await self._request("GET", f"/cars/{car_id}/tracker")

    async def set_tracker(
        self, car_id: int, *, tg_id: int, external_id: str, provider: str = "traccar"
    ) -> dict:
        return await self._actor_request(
            "PUT",
            f"/cars/{car_id}/tracker",
            json={"provider": provider, "external_id": external_id},
            tg_id=tg_id,
        )

    # --- Штрафы и ТО ---------------------------------------------------------
    async def fines(self, car_id: int) -> list[dict]:
        """Неоплаченные штрафы машины: оплаченные на экранах бота только мешают."""
        return await self._request(
            "GET", f"/cars/{car_id}/fines", params={"only_unpaid": "true"}
        )

    async def driver_fines(self, driver_id: int) -> list[dict]:
        """Неоплаченные штрафы самого водителя, а не всех, кто ездил на его машине."""
        return await self._request("GET", f"/drivers/{driver_id}/fines")

    async def fine(self, fine_id: int) -> dict:
        return await self._request("GET", f"/fines/{fine_id}")

    async def fleet_fines(self, *, tg_id: int, only_unpaid: bool = True) -> list[dict]:
        return await self._request(
            "GET",
            "/fines",
            params={"only_unpaid": "true" if only_unpaid else "false"},
            tg_id=tg_id,
        )

    async def check_fines(self, *, tg_id: int) -> dict:
        """Ставит проверку парка в очередь и отдаёт прогон, за которым следить."""
        return await self._request("POST", "/fines/check", tg_id=tg_id)

    async def task_run(self, run_id: int, *, tg_id: int) -> dict:
        return await self._request("GET", f"/task-runs/{run_id}", tg_id=tg_id)

    async def add_fine(self, car_id: int, *, tg_id: int, **payload: Any) -> dict:
        return await self._actor_request(
            "POST", f"/cars/{car_id}/fines", json=payload, tg_id=tg_id
        )

    async def pay_fine(self, fine_id: int, *, tg_id: int) -> dict:
        return await self._actor_request("POST", f"/fines/{fine_id}/pay", tg_id=tg_id)

    async def maintenance(self, car_id: int) -> list[dict]:
        return await self._request("GET", f"/cars/{car_id}/maintenance")

    async def set_maintenance(self, car_id: int, *, tg_id: int, **payload: Any) -> dict:
        return await self._actor_request(
            "PUT", f"/cars/{car_id}/maintenance", json=payload, tg_id=tg_id
        )

    async def maintenance_done(self, car_id: int, mtype: str, *, tg_id: int) -> dict:
        return await self._actor_request(
            "POST", f"/cars/{car_id}/maintenance/{mtype}/done", tg_id=tg_id
        )

    # --- Алерты и команды ----------------------------------------------------
    async def alert(self, alert_id: int) -> dict:
        return await self._request("GET", f"/alerts/{alert_id}")

    async def alerts(self, status: str = "open") -> list[dict]:
        return await self._request("GET", "/alerts", params={"status": status})

    async def pending_alerts(self) -> list[dict]:
        """Открытые алерты, которые ещё не доставляли (notified_at IS NULL)."""
        return await self._request(
            "GET", "/alerts", params={"status": "open", "pending": "true"}
        )

    async def mark_alert_notified(self, alert_id: int) -> dict:
        return await self._request("POST", f"/alerts/{alert_id}/notified")

    async def ack_alert(self, alert_id: int) -> dict:
        return await self._request("POST", f"/alerts/{alert_id}/ack")

    async def resolve_alert(self, alert_id: int) -> dict:
        return await self._request("POST", f"/alerts/{alert_id}/resolve")

    async def command(
        self,
        car_id: int,
        *,
        type: str,
        tg_id: int,
        alert_id: int | None = None,
        arm_if_unsafe: bool = False,
    ) -> dict:
        return await self._actor_request(
            "POST",
            f"/cars/{car_id}/commands",
            json={
                "type": type,
                "requested_by": tg_id,
                "alert_id": alert_id,
                "arm_if_unsafe": arm_if_unsafe,
            },
            tg_id=tg_id,
        )

    async def cancel_command(
        self, car_id: int, command_id: int, *, tg_id: int
    ) -> dict:
        return await self._actor_request(
            "POST",
            f"/cars/{car_id}/commands/{command_id}/cancel",
            tg_id=tg_id,
        )

    async def commands(self, car_id: int) -> list[dict]:
        return await self._request("GET", f"/cars/{car_id}/commands")
