
from __future__ import annotations

import base64
import io
import json
import math
import os
import re
import sys
from pathlib import Path
from typing import Any

_ROOT = Path(__file__).resolve().parent.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from categories import STANDARD_CATEGORIES, normalize_category  # noqa: E402

# 配置
try:
    from dotenv import load_dotenv

    def _load_env() -> None:

        here = Path(__file__).resolve().parent
        for base in [here, *here.parents][:5]:
            candidate = base / ".env"
            if candidate.is_file():
                load_dotenv(candidate)
                return
    _load_env()
except Exception:
    pass

# Key
LOCAL_API_KEY = ""

API_KEY = (LOCAL_API_KEY or os.getenv("DASHSCOPE_API_KEY", "")).strip()
BASE_URL = os.getenv("DASHSCOPE_BASE_URL", "https://dashscope.aliyuncs.com/compatible-mode/v1")
VISION_MODEL = os.getenv("VISION_MODEL", "qwen3-vl-plus")
ASR_MODEL = os.getenv("ASR_MODEL", "qwen3-asr-flash")
TEXT_MODEL = os.getenv("TEXT_MODEL", "qwen-plus")

CATEGORIES = list(STANDARD_CATEGORIES)
MAX_EDGE = 2000
MAX_IMAGE_BYTES = 8 * 1024 * 1024
MAX_AUDIO_BYTES = 20 * 1024 * 1024
IMAGE_MIME = {"image/jpeg", "image/png", "image/webp"}
AUDIO_MIME = {
    "audio/wav", "audio/x-wav", "audio/wave", "audio/mpeg", "audio/mp3",
    "audio/mp4", "audio/x-m4a", "audio/m4a", "audio/webm", "audio/ogg",
}

# 提示词
OCR_PROMPT = """你是小票识别模块。读出这张小票/支付截图里的信息，只输出 JSON：

{"amount": 数字或 null,
 "merchant": "商户名或 null",
 "date": "YYYY-MM-DD 或 null",
 "category": "餐饮/交通/购物/娱乐/学习/医疗/生活/其他",
 "items": ["商品1", "商品2"],
 "confidence": 0~1}

注意：
- amount 只取最终实付金额，优先「实付/合计/总计」，不要取商品单价、找零、优惠前金额。
- 看不清就填 null，不要猜。
- 只输出 JSON，不要解释。"""

TEXT_PROMPT = """把这句话转成记账 JSON，只输出 JSON：

{"amount": 数字或 null, "category": "餐饮/交通/购物/娱乐/学习/医疗/生活/其他",
 "date_text": "原样抄写时间词，如「昨天」「11月1号」，没说就填「今天」",
 "note": "原句"}

不要换算日期。"""

# 工具
def available() -> bool:
    return API_KEY.startswith("sk-") and len(API_KEY) > 12

def _client():
    if not API_KEY:
        raise RuntimeError("没有配置 DASHSCOPE_API_KEY")
    from openai import OpenAI

    return OpenAI(api_key=API_KEY, base_url=BASE_URL, timeout=60)

def _strip_fence(text: str) -> str:
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```[a-zA-Z]*\s*", "", cleaned)
        cleaned = re.sub(r"\s*```$", "", cleaned)
    return cleaned.strip()

def _parse_json(text: str) -> dict[str, Any]:
    return json.loads(_strip_fence(text))


_IMAGE_MIME_ALIASES = {
    "image/jpg": "image/jpeg",
    "image/pjpeg": "image/jpeg",
    "image/x-png": "image/png",
}
_AUDIO_MIME_ALIASES = {
    "audio/x-wav": "audio/wav",
    "audio/wave": "audio/wav",
    "audio/x-m4a": "audio/m4a",
    "audio/x-mp3": "audio/mpeg",
}


def normalize_image_mime(mime: str | None) -> str:
    value = (mime or "").strip().lower()
    return _IMAGE_MIME_ALIASES.get(value, value or "image/jpeg")


def normalize_audio_mime(mime: str | None) -> str:
    value = (mime or "").strip().lower()
    return _AUDIO_MIME_ALIASES.get(value, value or "audio/wav")


def _coerce_amount(value: Any) -> float | None:
    """Extract a positive amount from numbers or strings such as ``¥1,028.50元``."""
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        amount = float(value)
    elif isinstance(value, str):
        match = re.search(r"-?\d+(?:\.\d+)?", value.replace(",", "").strip())
        if not match:
            return None
        amount = float(match.group(0))
    else:
        return None
    if not math.isfinite(amount) or amount <= 0:
        return None
    return round(amount, 2)


def prepare_image(data: bytes) -> bytes:
    from PIL import Image, ImageOps

    if len(data) > MAX_IMAGE_BYTES:
        raise ValueError("图片超过 8MB")
    image = ImageOps.exif_transpose(Image.open(io.BytesIO(data))).convert("RGB")
    if max(image.size) > MAX_EDGE:
        image.thumbnail((MAX_EDGE, MAX_EDGE))
    buffer = io.BytesIO()
    image.save(buffer, format="JPEG", quality=88)
    return buffer.getvalue()

def _recognize_image(data: bytes) -> dict[str, Any]:
    jpeg = prepare_image(data)
    b64 = base64.b64encode(jpeg).decode("ascii")
    resp = _client().chat.completions.create(
        model=VISION_MODEL,
        messages=[{
            "role": "user",
            "content": [
                {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64}"}},
                {"type": "text", "text": OCR_PROMPT},
            ],
        }],
        temperature=0.1,
    )
    raw = resp.choices[0].message.content
    result = _parse_json(raw)
    result["raw"] = raw
    result.setdefault("amount", None)
    result.setdefault("confidence", 0.6)
    result["category"] = normalize_category(result.get("category"))
    return result

def _speech_to_text(data: bytes, mime: str) -> str:
    resp = _client().chat.completions.create(
        model=ASR_MODEL,
        messages=[{
            "role": "user",
            "content": [{
                "type": "input_audio",
                "input_audio": {"data": f"data:{mime};base64,{base64.b64encode(data).decode('ascii')}"},
            }],
        }],
        stream=False,
        extra_body={"asr_options": {"language": "zh", "enable_itn": True}},
    )
    content = resp.choices[0].message.content
    if isinstance(content, list):
        content = "".join(i.get("text", "") if isinstance(i, dict) else str(i) for i in content)
    return str(content).strip()

def _text_to_record(text: str) -> dict[str, Any]:
    resp = _client().chat.completions.create(
        model=TEXT_MODEL,
        messages=[{"role": "user", "content": f"{TEXT_PROMPT}\n\n输入：{text}"}],
        temperature=0.1,
        response_format={"type": "json_object"},
    )
    record = _parse_json(resp.choices[0].message.content)
    record["category"] = normalize_category(record.get("category"))
    return record


def resolve_date_text(date_text: str | None) -> str | None:
    """把「昨天/前天/今天/N月N日」转成 ISO 日期；无法判断则返回 None。"""
    from datetime import date, timedelta

    if not isinstance(date_text, str) or not date_text.strip():
        return None
    text = date_text.strip()
    today = date.today()
    try:
        return date.fromisoformat(text[:10]).isoformat()
    except ValueError:
        pass
    if "大前天" in text:
        return (today - timedelta(days=3)).isoformat()
    if "前天" in text:
        return (today - timedelta(days=2)).isoformat()
    if "昨天" in text or "昨日" in text:
        return (today - timedelta(days=1)).isoformat()
    if "今天" in text or "今日" in text or text == "":
        return today.isoformat()
    import re as _re
    match = _re.search(r"(\d{1,2})\s*月\s*(\d{1,2})\s*[日号]?", text)
    if match:
        month, day = int(match.group(1)), int(match.group(2))
        for year in (today.year, today.year - 1):
            try:
                return date(year, month, day).isoformat()
            except ValueError:
                continue
    return None

# 对外接口
def _ok(source: str, **fields: Any) -> dict[str, Any]:
    base = {
        "ok": True, "source": source, "amount": None, "occurred_on": None,
        "category": "其他", "subcategory": None, "merchant": None,
        "note": None, "confidence": 0.0, "raw": None, "error": None,
    }
    base.update(fields)
    return base

def _err(source: str, code: str, message: str) -> dict[str, Any]:
    return {"ok": False, "source": source, "error": {"code": code, "message": message}}

def recognize(image: bytes, *, mime: str = "image/jpeg") -> dict[str, Any]:
#图片
    try:
        if not available():
            return _err("image", "NO_KEY", "服务端未配置有效的 DASHSCOPE_API_KEY")
        if not image:
            return _err("image", "EMPTY", "图片是空的")
        mime = normalize_image_mime(mime)
        if mime not in IMAGE_MIME:
            return _err("image", "UNSUPPORTED_TYPE", f"不支持的图片格式：{mime}")
        if len(image) > MAX_IMAGE_BYTES:
            return _err("image", "TOO_LARGE", "图片超过 8MB，请先压缩")

        result = _recognize_image(image)
        amount = _coerce_amount(result.get("amount"))
        if amount is None:
            return _err("image", "NO_AMOUNT", "没能从小票上读出有效金额，请手工填写")

        return _ok(
            "image",
            amount=amount,
            occurred_on=resolve_date_text(result.get("date")),
            category=normalize_category(result.get("category")),
            merchant=result.get("merchant") or None,
            note="、".join(result.get("items") or []) or result.get("merchant"),
            confidence=float(result.get("confidence") or 0.6),
            raw=result.get("raw"),
        )
    except Exception as exc:
        return _err("image", "MODEL_ERROR", f"{type(exc).__name__}: {exc}"[:200])

def transcribe(audio: bytes, *, mime: str = "audio/wav") -> dict[str, Any]:
#语音
    try:
        if not available():
            return _err("audio", "NO_KEY", "服务端未配置有效的 DASHSCOPE_API_KEY")
        if not audio:
            return _err("audio", "EMPTY", "音频是空的")
        mime = normalize_audio_mime(mime)
        if mime not in AUDIO_MIME:
            return _err("audio", "UNSUPPORTED_TYPE", f"不支持的音频格式：{mime}")
        if len(audio) > MAX_AUDIO_BYTES:
            return _err("audio", "TOO_LARGE", "音频超过 20MB")

        text = _speech_to_text(audio, mime)
        record = _text_to_record(text) if text else {}
        occurred_on = resolve_date_text(record.get("date_text")) or resolve_date_text(text)
        amount = _coerce_amount(record.get("amount"))
        return _ok("audio", amount=amount, occurred_on=occurred_on,
                   category=normalize_category(record.get("category")),
                   note=record.get("note") or text, confidence=0.7, raw=text)
    except Exception as exc:
        return _err("audio", "MODEL_ERROR", f"{type(exc).__name__}: {exc}"[:200])

__all__ = [
    "recognize", "transcribe", "available", "CATEGORIES",
    "normalize_image_mime", "normalize_audio_mime",
]