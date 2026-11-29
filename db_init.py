"""Initialize the SQLite schema without injecting demo data by default.

Run ``python db_init.py`` for a clean ledger, or
``python db_init.py --with-demo`` to insert the single legacy demo record.
FINANCE_DB_PATH is honored so local and container paths stay consistent.
"""

import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

import database_manager as db  # noqa: E402


DEMO_RECORD = (35.5, "餐饮", "肯德基", "2026-11-28 12:30:00")


def init_database(with_demo: bool = False) -> None:
    db.init_db()
    print(f"✅ 数据库初始化成功：{Path(db.DB_PATH).resolve()}")

    if not with_demo:
        return

    conn = db.sqlite3.connect(db.DB_PATH)
    try:
        exists = conn.execute(
            "SELECT COUNT(*) FROM transactions "
            "WHERE amount = ? AND merchant = ? AND trans_time = ?",
            DEMO_RECORD[:1] + DEMO_RECORD[2:],
        ).fetchone()[0]
        if exists == 0:
            conn.execute(
                "INSERT INTO transactions (amount, category, merchant, trans_time) "
                "VALUES (?, ?, ?, ?)",
                DEMO_RECORD,
            )
            conn.commit()
            print("✅ 已插入一条演示数据（--with-demo）")
        else:
            print("✅ 演示数据已存在，跳过插入")
    finally:
        conn.close()


if __name__ == "__main__":
    init_database(with_demo="--with-demo" in sys.argv)
