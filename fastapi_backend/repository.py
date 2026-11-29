"""SQLite-backed storage for the FastAPI backend.

The API used to keep ``records = []`` in memory (lost on restart).  This module
maps the API's record shape (``item/money/category/date``) onto the shared
``transactions`` table in ``database_manager.py`` so that all modules operate on
one persistent ledger.

Record shape returned to callers::

    {"id": int, "item": str, "money": float, "category": str, "date": "YYYY-MM-DD"}

The optional ``time`` key ("HH:MM") is preserved when available and is used by
the day-period statistics to bucket expenses by hour.
"""

from __future__ import annotations

import sqlite3
import sys
from datetime import date, datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import database_manager as db  # noqa: E402

DEFAULT_TIME = "12:00:00"


def ensure_db() -> None:
    """Create tables if needed. Safe to call on every request."""
    db.init_db()


def _row_to_record(row: tuple[Any, ...]) -> dict[str, Any]:
    trans_time = str(row[4] or "")
    day = trans_time[:10]
    clock = trans_time[11:16] if len(trans_time) >= 16 else DEFAULT_TIME[:5]
    return {
        "id": int(row[0]),
        "item": row[3] or "消费",
        "money": float(row[1]),
        "category": row[2] or "其他",
        "date": day,
        "time": clock,
    }


def _connect() -> sqlite3.Connection:
    ensure_db()
    return sqlite3.connect(db.DB_PATH)


def list_records() -> list[dict[str, Any]]:
    conn = _connect()
    try:
        rows = conn.execute(
            "SELECT id, amount, category, merchant, trans_time "
            "FROM transactions ORDER BY id"
        ).fetchall()
        return [_row_to_record(row) for row in rows]
    finally:
        conn.close()


def get_record(record_id: int) -> dict[str, Any] | None:
    conn = _connect()
    try:
        row = conn.execute(
            "SELECT id, amount, category, merchant, trans_time "
            "FROM transactions WHERE id = ?",
            (record_id,),
        ).fetchone()
        return _row_to_record(row) if row else None
    finally:
        conn.close()


def add_record(
    item: str,
    money: float,
    category: str,
    expense_date: str,
    trans_time: str | None = None,
) -> dict[str, Any]:
    """Insert a confirmed expense and return the stored record."""
    day = str(expense_date)[:10]
    try:
        date.fromisoformat(day)
    except ValueError as exc:
        raise ValueError("消费日期格式错误") from exc

    clock = (trans_time or DEFAULT_TIME)[:8]
    if len(clock) == 5:
        clock += ":00"
    stamp = f"{day} {clock}"

    conn = _connect()
    try:
        cursor = conn.execute(
            "INSERT INTO transactions (amount, category, merchant, trans_time) "
            "VALUES (?, ?, ?, ?)",
            (float(money), category, item.strip(), stamp),
        )
        conn.commit()
        record_id = int(cursor.lastrowid)
    finally:
        conn.close()

    return {
        "id": record_id,
        "item": item.strip(),
        "money": float(money),
        "category": category,
        "date": day,
        "time": clock[:5],
    }


def update_record(record_id: int, item: str, money: float, category: str) -> dict[str, Any] | None:
    conn = _connect()
    try:
        cursor = conn.execute(
            "UPDATE transactions SET amount = ?, category = ?, merchant = ? WHERE id = ?",
            (float(money), category, item.strip(), record_id),
        )
        conn.commit()
        if cursor.rowcount == 0:
            return None
    finally:
        conn.close()
    return get_record(record_id)


def delete_record(record_id: int) -> bool:
    conn = _connect()
    try:
        cursor = conn.execute("DELETE FROM transactions WHERE id = ?", (record_id,))
        conn.commit()
        return cursor.rowcount > 0
    finally:
        conn.close()


def as_datetime(record: dict[str, Any]) -> datetime:
    """Build a datetime for time-bucket statistics (defaults to noon)."""
    day = date.fromisoformat(str(record["date"])[:10])
    clock = str(record.get("time") or DEFAULT_TIME[:5])
    try:
        hour, minute = (int(part) for part in clock.split(":")[:2])
    except (ValueError, TypeError):
        hour, minute = 12, 0
    return datetime(day.year, day.month, day.day, hour, minute)


__all__ = [
    "ensure_db", "list_records", "get_record", "add_record", "update_record",
    "delete_record", "as_datetime",
]
