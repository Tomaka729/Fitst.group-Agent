"""Offline smoke test for the SQLite layer.

Uses a temporary database so it never touches the real ledger. Safe to rerun.
"""

import os
import sqlite3
import tempfile
from pathlib import Path

os.environ["FINANCE_DB_PATH"] = str(Path(tempfile.gettempdir()) / "ledger_test_db.sqlite3")

import database_manager as db  # noqa: E402

db.init_db()
print("1. 数据库初始化完毕：", db.DB_PATH)

conn = sqlite3.connect(db.DB_PATH)
cursor = conn.cursor()
cursor.execute("DELETE FROM transactions WHERE merchant IN ('沙县', '地铁')")
cursor.execute(
    "INSERT INTO transactions (amount, category, merchant, trans_time) VALUES (?, ?, ?, ?)",
    (25.0, "餐饮", "沙县", "2026-11-21 12:00:00"),
)
cursor.execute(
    "INSERT INTO transactions (amount, category, merchant, trans_time) VALUES (?, ?, ?, ?)",
    (10.0, "交通", "地铁", "2026-11-21 13:00:00"),
)
cursor.execute(
    "INSERT OR REPLACE INTO budgets (category, month_limit) VALUES (?, ?)",
    ("餐饮", 50.0),
)
conn.commit()
conn.close()
print("2. 测试数据插入完毕（临时库，可重复运行）")

stats = db.get_category_stats("2026-11")
print(f"3. 分类统计结果 (月份 2026-11): {stats}")
warning = db.check_budget("餐饮")
print(f"4. 餐饮预算检查结果: {warning}")

print("5. 尝试测试危险 SQL...")
try:
    db.execute_llm_sql("DROP TABLE transactions")
except Exception as exc:
    print(f"   拦截成功: {exc}")

res = db.execute_llm_sql("SELECT * FROM transactions WHERE category = '餐饮'")
print(f"6. 模拟大模型查询餐饮记录结果: {res}")

print("\n--- 测试 C++ 模块结合数据库 ---")
print("C++ / Python 回退聚合结果:", db.get_cpp_category_stats("2026-11"))
