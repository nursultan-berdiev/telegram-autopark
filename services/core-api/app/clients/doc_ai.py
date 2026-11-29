"""Распознавание фото документов водителя (паспорт/ID-карта КР, водительское
удостоверение) — тем же ИИ и теми же backend'ами, что чеки (app.clients.ai_gateway).

Возвращает словарь только с понятными полями; всё, что модель прислала не в том
формате (дата не ISO, номер с мусором), отбрасывается — в поля водителя уходит
лишь проверенное.
"""
from __future__ import annotations

import base64
import os
import re
import tempfile
from datetime import date

from app.clients import ai_gateway as ai
from app.config import settings

PASSPORT_SCHEMA = {
    "readable": "boolean — это паспорт или ID-карта гражданина и данные читаются",
    "full_name": "string|null — фамилия, имя, отчество кириллицей, как в документе",
    "birth_date": "string|null — дата рождения, YYYY-MM-DD",
    "personal_number": "string|null — ПИН (персональный номер, 14 цифр), только цифры",
    "document_number": "string|null — серия и номер документа без пробелов, например ID1234567 или AN1234567",
    "issued_by": "string|null — кем выдан (орган), например МКК 211041",
    "issued_on": "string|null — дата выдачи, YYYY-MM-DD",
    "expires_on": "string|null — действителен до, YYYY-MM-DD",
    "note": "string|null — коротко, если что-то не читается",
}

LICENSE_SCHEMA = {
    "readable": "boolean — это водительское удостоверение и данные читаются",
    "full_name": "string|null — фамилия, имя, отчество кириллицей, как в документе",
    "birth_date": "string|null — дата рождения, YYYY-MM-DD",
    "document_number": "string|null — номер удостоверения без пробелов",
    "categories": "string|null — открытые категории через запятую, например B, C",
    "issued_on": "string|null — дата выдачи, YYYY-MM-DD",
    "expires_on": "string|null — действительно до, YYYY-MM-DD",
    "note": "string|null — коротко, если что-то не читается",
}

_SCHEMAS = {"passport": PASSPORT_SCHEMA, "license": LICENSE_SCHEMA}

_INSTRUCTIONS = {
    "passport": (
        "На фото — паспорт или ID-карта гражданина Кыргызстана (лицевая или "
        "оборотная сторона). Перепиши поля, которые видны на этой стороне; чего "
        "не видно — null. Ничего не выдумывай. Если это не паспорт или текст не "
        "читается — readable=false."
    ),
    "license": (
        "На фото — водительское удостоверение (лицевая или оборотная сторона). "
        "Перепиши поля, которые видны на этой стороне; чего не видно — null. "
        "Ничего не выдумывай. Если это не водительское удостоверение или текст "
        "не читается — readable=false."
    ),
}

_DATE_KEYS = ("birth_date", "issued_on", "expires_on")


def group_of(kind: str) -> str:
    return "passport" if kind.startswith("passport") else "license"


def _clean(group: str, data: dict) -> dict:
    out: dict = {"readable": bool(data.get("readable"))}
    for key in _SCHEMAS[group]:
        if key == "readable":
            continue
        value = data.get(key)
        if not isinstance(value, str) or not value.strip():
            continue
        value = " ".join(value.split())
        if key in _DATE_KEYS:
            try:
                value = date.fromisoformat(value[:10]).isoformat()
            except ValueError:
                continue
        elif key == "personal_number":
            value = re.sub(r"\D", "", value)
            if len(value) != 14:
                continue
        elif key == "document_number":
            value = re.sub(r"[\s\-]", "", value).upper()
            if not re.fullmatch(r"[A-ZА-Я0-9№]{4,20}", value):
                continue
        out[key] = value[:256]
    return out


def _tool(group: str) -> dict:
    props = {}
    for key, desc in _SCHEMAS[group].items():
        typ = "boolean" if key == "readable" else ["string", "null"]
        props[key] = {"type": typ, "description": desc}
    return {
        "name": "report_document",
        "description": "Сообщить поля, прочитанные с фото документа.",
        "input_schema": {"type": "object", "properties": props, "required": ["readable"]},
    }


async def _api(group: str, image: bytes, media_type: str) -> dict:
    response = await ai._get_client().messages.create(
        model=settings.anthropic_model,
        max_tokens=1024,
        tools=[_tool(group)],
        tool_choice={"type": "tool", "name": "report_document"},
        messages=[
            {
                "role": "user",
                "content": [
                    {"type": "image", "source": {"type": "base64", "media_type": media_type, "data": base64.standard_b64encode(image).decode()}},
                    {"type": "text", "text": _INSTRUCTIONS[group]},
                ],
            }
        ],
    )
    for block in response.content:
        if block.type == "tool_use" and block.name == "report_document":
            return dict(block.input)  # type: ignore[arg-type]
    return {}


async def _http(group: str, image: bytes, media_type: str) -> dict:
    body = await ai._gateway_post(
        "/v1/extract",
        {
            "image_base64": base64.standard_b64encode(image).decode(),
            "media_type": media_type,
            "instruction": _INSTRUCTIONS[group],
            "schema": _SCHEMAS[group],
            "model": settings.gateway_model,
        },
    )
    return body.get("data") or {}


async def _cli(group: str, image: bytes, media_type: str) -> dict:
    fd, path = tempfile.mkstemp(suffix=ai._MEDIA_EXT.get(media_type, ".jpg"), prefix="doc_")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(image)
        prompt = (
            f"Прочитай изображение по абсолютному пути {path} инструментом Read. "
            f"{_INSTRUCTIONS[group]} Ответь СТРОГО одним JSON-объектом без markdown с ключами: "
            + ", ".join(f"{k} ({v})" for k, v in _SCHEMAS[group].items())
        )
        envelope = await ai._run_claude_cli(
            ["-p", prompt, "--output-format", "json", "--allowedTools", "Read",
             "--add-dir", os.path.dirname(path), "--model", settings.claude_cli_model]
        )
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass
    return ai._extract_json(str(envelope.get("result") or ""))


async def recognize_document(kind: str, image: bytes, media_type: str) -> dict:
    """Поля с фото стороны документа. Бросает исключение, если сервис ИИ не ответил."""
    group = group_of(kind)
    backend = ai._resolve_backend()
    if backend == "http":
        raw = await _http(group, image, media_type)
    elif backend == "cli":
        raw = await _cli(group, image, media_type)
    else:
        raw = await _api(group, image, media_type)
    return _clean(group, raw if isinstance(raw, dict) else {})
