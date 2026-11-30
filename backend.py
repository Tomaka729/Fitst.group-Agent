"""Optional backend adapter for the NiceGUI workbench.

Default mode uses local demo data and does not send any HTTP requests.

To connect the bundled FastAPI backend:
1. Start it: cd fastapi_backend && uvicorn main:app --port 8001
   (or run `python run_all.py` to start both backend and frontend).
2. Set BACKEND_USE_STATS=1 / BACKEND_USE_CHAT=1 / BACKEND_USE_OCR=1.
3. Request/response formats already match /api/stats, /llm/query,
   /ocr/recognize, /ocr/transcribe and /ocr/confirm.
Custom backends: adapt build_* and parse_* functions below.
"""

from __future__ import annotations

import os
from datetime import date
from typing import Any

import httpx

# ---------------------------------------------------------------------------
# Basic configuration
# 默认仍为纯本地演示模式；设置环境变量 BACKEND_USE_STATS=1 / BACKEND_USE_CHAT=1
# 即可接入本机 FastAPI（无需修改代码）。
# ---------------------------------------------------------------------------
USE_BACKEND_STATS = os.getenv("BACKEND_USE_STATS", "0").strip().lower() in ("1", "true", "yes")
USE_BACKEND_CHAT = os.getenv("BACKEND_USE_CHAT", "0").strip().lower() in ("1", "true", "yes")
USE_BACKEND_OCR = os.getenv("BACKEND_USE_OCR", "0").strip().lower() in ("1", "true", "yes")

BASE_URL = os.getenv("BACKEND_BASE_URL", "http://127.0.0.1:8001")
STATS_PATH = "/api/stats"
CHAT_PATH = "/llm/query"
ADD_TEXT_PATH = "/add/text"
RECORDS_PATH = "/records"
OCR_IMAGE_PATH = "/ocr/recognize"
OCR_AUDIO_PATH = "/ocr/transcribe"
OCR_CONFIRM_PATH = "/ocr/confirm"

REQUEST_TIMEOUT = 20.0
CHAT_TIMEOUT = 90.0

# Optional authentication headers.
HEADERS: dict[str, str] = {
    # "Authorization": "Bearer ****",
}


class BackendError(RuntimeError):
    """Raised when the backend is not configured or returns invalid data."""


def _http_error_message(exc: httpx.HTTPStatusError, fallback: str) -> str:
    """Prefer the backend's structured error message over httpx's generic text."""
    try:
        body = exc.response.json()
    except ValueError:
        return fallback
    if isinstance(body, dict):
        detail = body.get("detail")
        if isinstance(detail, dict) and detail.get("message"):
            return str(detail["message"])
        if body.get("message"):
            return str(body["message"])
    return fallback


def _base_url() -> str:
    value = BASE_URL.strip()
    if not value or "****" in value:
        raise BackendError("请设置环境变量 BACKEND_BASE_URL")
    return value.rstrip("/")


def _endpoint(path: str) -> str:
    value = path.strip()
    if not value or "****" in value:
        raise BackendError("接口路径配置无效，请检查 backend.py")
    if not value.startswith("/"):
        value = "/" + value
    return _base_url() + value


# ---------------------------------------------------------------------------
# REQUEST FORMAT
# Aligned with the bundled FastAPI backend. Replace for a custom backend.
# ---------------------------------------------------------------------------
def build_stats_params(period: str, anchor: date) -> dict[str, Any]:
    """Query parameters sent to GET /api/stats."""
    return {
        "period": period,
        "anchor": anchor.isoformat(),
    }


def build_chat_payload(message: str) -> dict[str, Any]:
    """JSON body sent to POST /llm/query (TextRecord)."""
    return {
        "text": message,
    }


# ---------------------------------------------------------------------------
# RESPONSE FORMAT
# Aligned with /api/stats and /llm/query. Adapt for a custom backend.
# ---------------------------------------------------------------------------
def parse_stats_response(payload: Any) -> dict[str, Any]:
    """Return the stats object consumed by the UI.

    The UI expects this structure (replace with actual backend field names here):

    {
        "range_label": "2026年11月",
        "total": 7139.0,
        "count": 54,
        "average": 339.95,
        "change_direction": "up" | "down" | "flat" | "none",
        "change_pct": 12.3,
        "previous_period_label": "上月",
        "top_category": {
            "label": "购物",
            "color": "#D46484",
            "amount": 4897.0,
            "share": 68.6
        },
        "categories": [
            {"label": "交通", "color": "#5576D9", "amount": 362.0, "share": 5.1},
            ...
        ],
        "trend_labels": ["1日", "2日", ...],
        "trend": [620.0, 842.0, ...],
        "previous_trend": [280.0, 203.0, ...]
    }
    """
    data = payload.get("data", payload) if isinstance(payload, dict) else payload
    if not isinstance(data, dict):
        raise BackendError("统计接口返回格式不正确：应为对象")

    data = dict(data)
    data.setdefault("change_direction", "none")
    data.setdefault("change_pct", None)
    data.setdefault("previous_period_label", "上期")
    data.setdefault("top_category", None)

    required = ("range_label", "total", "count", "average", "categories", "trend_labels", "trend", "previous_trend")
    missing = [key for key in required if key not in data]
    if missing:
        raise BackendError("统计接口缺少字段：" + "、".join(missing))
    return data


def parse_chat_response(payload: Any) -> str:
    """Extract the assistant reply from the backend response."""
    if isinstance(payload, str):
        return payload
    data = payload.get("data", payload) if isinstance(payload, dict) else payload
    if isinstance(data, str):
        return data
    if isinstance(data, dict):
        # FastAPI /llm/query 把自然语言答复放在 answer 字段
        for key in ("answer", "reply", "message", "content", "text"):
            value = data.get(key)
            if isinstance(value, str) and value.strip():
                return value
    if isinstance(payload, dict):
        for key in ("answer", "reply", "message", "content", "text"):
            value = payload.get(key)
            if isinstance(value, str) and value.strip():
                return value
    raise BackendError("聊天接口返回格式不正确：未找到回复文本")


# ---------------------------------------------------------------------------
# HTTP requests
# ---------------------------------------------------------------------------
async def fetch_stats(period: str, anchor: date) -> dict[str, Any]:
    if not USE_BACKEND_STATS:
        raise BackendError("统计后端尚未启用")
    try:
        async with httpx.AsyncClient(
            timeout=REQUEST_TIMEOUT,
            headers=HEADERS or None,
        ) as client:
            response = await client.get(
                _endpoint(STATS_PATH),
                params=build_stats_params(period, anchor),
            )
            response.raise_for_status()
            try:
                payload = response.json()
            except ValueError as exc:
                raise BackendError("统计接口没有返回有效 JSON") from exc
            return parse_stats_response(payload)
    except BackendError:
        raise
    except httpx.HTTPError as exc:
        raise BackendError(f"统计接口请求失败：{exc}") from exc


async def send_chat(message: str) -> str:
    if not USE_BACKEND_CHAT:
        raise BackendError("聊天后端尚未启用")
    try:
        async with httpx.AsyncClient(
            timeout=CHAT_TIMEOUT,
            headers=HEADERS or None,
        ) as client:
            response = await client.post(
                _endpoint(CHAT_PATH),
                json=build_chat_payload(message),
            )
            response.raise_for_status()
            try:
                payload = response.json()
            except ValueError as exc:
                raise BackendError("聊天接口没有返回有效 JSON") from exc
            return parse_chat_response(payload)
    except BackendError:
        raise
    except httpx.HTTPError as exc:
        raise BackendError(f"聊天接口请求失败：{exc}") from exc


async def add_text(message: str) -> dict[str, Any]:
    """Create a ledger entry from a natural-language expense sentence."""
    if not USE_BACKEND_CHAT:
        raise BackendError("后端尚未启用")
    try:
        async with httpx.AsyncClient(
            timeout=REQUEST_TIMEOUT,
            headers=HEADERS or None,
        ) as client:
            response = await client.post(
                _endpoint(ADD_TEXT_PATH),
                json={"text": message},
            )
            response.raise_for_status()
            try:
                payload = response.json()
            except ValueError as exc:
                raise BackendError("记账接口没有返回有效 JSON") from exc
            if not isinstance(payload, dict):
                raise BackendError("记账接口返回格式不正确")
            if payload.get("success") is False:
                raise BackendError(str(payload.get("message") or "记账失败"))
            return payload
    except BackendError:
        raise
    except httpx.HTTPStatusError as exc:
        raise BackendError(_http_error_message(exc, "记账请求失败")) from exc
    except httpx.HTTPError as exc:
        raise BackendError(f"记账接口请求失败：{exc}") from exc


async def list_records() -> list[dict[str, Any]]:
    if not USE_BACKEND_CHAT:
        raise BackendError("账单后端尚未启用")
    try:
        async with httpx.AsyncClient(
            timeout=REQUEST_TIMEOUT,
            headers=HEADERS or None,
        ) as client:
            response = await client.get(_endpoint(RECORDS_PATH))
            response.raise_for_status()
            try:
                payload = response.json()
            except ValueError as exc:
                raise BackendError("账单接口没有返回有效 JSON") from exc
            records = payload.get("records") if isinstance(payload, dict) else payload
            if not isinstance(records, list):
                raise BackendError("账单接口返回格式不正确")
            return [record for record in records if isinstance(record, dict)]
    except BackendError:
        raise
    except httpx.HTTPStatusError as exc:
        raise BackendError(_http_error_message(exc, "获取账单失败")) from exc
    except httpx.HTTPError as exc:
        raise BackendError(f"获取账单失败：{exc}") from exc


async def update_record(record_id: int, item: str, money: float) -> dict[str, Any]:
    if not USE_BACKEND_CHAT:
        raise BackendError("账单后端尚未启用")
    try:
        async with httpx.AsyncClient(
            timeout=REQUEST_TIMEOUT,
            headers=HEADERS or None,
        ) as client:
            response = await client.put(
                _endpoint(f"{RECORDS_PATH}/{int(record_id)}"),
                json={"item": item, "money": money},
            )
            response.raise_for_status()
            try:
                payload = response.json()
            except ValueError as exc:
                raise BackendError("修改账单接口没有返回有效 JSON") from exc
            if not isinstance(payload, dict):
                raise BackendError("修改账单接口返回格式不正确")
            return payload
    except BackendError:
        raise
    except httpx.HTTPStatusError as exc:
        raise BackendError(_http_error_message(exc, "修改账单失败")) from exc
    except httpx.HTTPError as exc:
        raise BackendError(f"修改账单失败：{exc}") from exc


async def delete_record(record_id: int) -> bool:
    if not USE_BACKEND_CHAT:
        raise BackendError("账单后端尚未启用")
    try:
        async with httpx.AsyncClient(
            timeout=REQUEST_TIMEOUT,
            headers=HEADERS or None,
        ) as client:
            response = await client.delete(
                _endpoint(f"{RECORDS_PATH}/{int(record_id)}"),
            )
            response.raise_for_status()
            return True
    except BackendError:
        raise
    except httpx.HTTPStatusError as exc:
        raise BackendError(_http_error_message(exc, "删除账单失败")) from exc
    except httpx.HTTPError as exc:
        raise BackendError(f"删除账单失败：{exc}") from exc


# ---------------------------------------------------------------------------
# OCR / ASR request helpers
# 上传走 multipart；返回的草稿由用户确认后才通过 /ocr/confirm 入库。
# ---------------------------------------------------------------------------
def normalize_upload_mime(kind: str, mime: str | None, filename: str | None = None) -> str:
    """Normalize browser-reported MIME types before sending them to FastAPI."""
    value = (mime or "").strip().lower()
    name = (filename or "").lower()

    if kind == "image":
        if value in ("image/jpg", "image/jpeg", "image/pjpeg") or name.endswith((".jpg", ".jpeg")):
            return "image/jpeg"
        if value == "image/png" or name.endswith(".png"):
            return "image/png"
        if value == "image/webp" or name.endswith(".webp"):
            return "image/webp"
        return value or "image/jpeg"

    if value in ("audio/x-wav", "audio/wave", "audio/wav") or name.endswith(".wav"):
        return "audio/wav"
    if value in ("audio/mp3", "audio/x-mp3", "audio/mpeg") or name.endswith(".mp3"):
        return "audio/mpeg"
    if value in ("audio/mp4", "audio/m4a", "audio/x-m4a") or name.endswith((".m4a", ".mp4")):
        return "audio/mp4"
    if value in ("audio/webm", "audio/ogg", "audio/opus"):
        return value
    return value or "audio/wav"


async def recognize_upload(kind: str, data: bytes, mime: str) -> dict[str, Any]:
    """POST an image or audio upload and return the structured draft."""
    if not USE_BACKEND_OCR:
        raise BackendError("OCR 后端尚未启用")
    if kind not in ("image", "audio"):
        raise BackendError("未知上传类型")
    path = OCR_IMAGE_PATH if kind == "image" else OCR_AUDIO_PATH
    filename = "upload.png" if kind == "image" else "upload.wav"
    try:
        async with httpx.AsyncClient(timeout=CHAT_TIMEOUT, headers=HEADERS or None) as client:
            response = await client.post(
                _endpoint(path),
                files={"file": (filename, data, mime)},
            )
            response.raise_for_status()
            try:
                payload = response.json()
            except ValueError as exc:
                raise BackendError("识别接口没有返回有效 JSON") from exc
            if not isinstance(payload, dict):
                raise BackendError("识别接口返回格式不正确")
            if not payload.get("ok", True):
                error = payload.get("error") or {}
                raise BackendError(error.get("message") or "识别失败")
            return payload
    except BackendError:
        raise
    except httpx.HTTPStatusError as exc:
        raise BackendError(_http_error_message(exc, "识别请求失败")) from exc
    except httpx.HTTPError as exc:
        raise BackendError(f"识别接口请求失败：{exc}") from exc


async def confirm_ocr(
    item: str,
    money: float,
    category: str,
    expense_date: str,
    force: bool = False,
) -> dict[str, Any]:
    """Confirm a corrected draft and persist it through the FastAPI backend."""
    if not USE_BACKEND_OCR:
        raise BackendError("OCR 后端尚未启用")
    try:
        async with httpx.AsyncClient(timeout=REQUEST_TIMEOUT, headers=HEADERS or None) as client:
            response = await client.post(
                _endpoint(OCR_CONFIRM_PATH),
                json={
                    "item": item,
                    "money": money,
                    "category": category,
                    "date": expense_date,
                },
                params={"force": "true"} if force else None,
            )
            response.raise_for_status()
            payload = response.json()
            if isinstance(payload, dict) and payload.get("success") is False:
                raise BackendError(str(payload.get("message") or "确认失败"))
            return payload if isinstance(payload, dict) else {}
    except BackendError:
        raise
    except httpx.HTTPStatusError as exc:
        raise BackendError(_http_error_message(exc, "确认失败")) from exc
    except httpx.HTTPError as exc:
        raise BackendError(f"确认请求失败：{exc}") from exc
