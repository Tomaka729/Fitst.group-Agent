"""把本目录的 seed_transactions.csv 批量导入运行中的 FastAPI 账本。

用途：让评审无需手工构造数据，即可把 31 笔已确认演示账目写进 SQLite，
再用工作台的统计 / 查账功能直接查看结果。全程只走本地 HTTP 接口，
不调用任何 AI 接口。

用法（需先启动后端；run_all.py 或 cd fastapi_backend && uvicorn main:app）：

    python expense_demo/demo_data/import_demo_csv.py
    BACKEND_BASE_URL=http://127.0.0.1:8001 python expense_demo/demo_data/import_demo_csv.py

可选参数：
    --dry-run    只解析并打印将要导入的记录，不实际写入
    --include-pending  连 pending 草稿行也一起导入（默认只导入 confirmed）

导入走 POST /add 接口，用 expense_date 保留原始日期、category_override
保留原始类别；force=true 让脚本可重复运行而不被查重拦截。
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

CSV_PATH = Path(__file__).with_name("seed_transactions.csv")


def base_url() -> str:
    return os.getenv("BACKEND_BASE_URL", "http://127.0.0.1:8001").rstrip("/")


def load_rows(include_pending: bool) -> list[dict]:
    if not CSV_PATH.is_file():
        raise SystemExit(f"找不到演示数据文件：{CSV_PATH}")
    with CSV_PATH.open(encoding="utf-8-sig", newline="") as fh:
        rows = list(csv.DictReader(fh))
    if not include_pending:
        rows = [r for r in rows if r.get("status") == "confirmed"]
    return rows


def import_one(row: dict, dry_run: bool) -> bool:
    if dry_run:
        print(f"  [dry-run] {row['occurred_at']} {row['merchant']} ¥{row['amount']} {row['category']}")
        return True

    payload = json.dumps(
        {"item": row["merchant"], "money": float(row["amount"])},
        ensure_ascii=False,
    ).encode("utf-8")
    query = urllib.parse.urlencode(
        {
            "expense_date": row["occurred_at"],
            "category_override": row["category"],
            "force": "true",
        }
    )
    request = urllib.request.Request(
        f"{base_url()}/add?{query}",
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=10) as response:
            response.read()
        return True
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "replace")
        print(f"  ✗ {row['merchant']} HTTP {exc.code}: {detail}", file=sys.stderr)
        return False
    except urllib.error.URLError as exc:
        print(f"  ✗ 无法连接后端 {base_url()}: {exc.reason}", file=sys.stderr)
        print("    请先启动：python run_all.py", file=sys.stderr)
        raise SystemExit(1)


def main() -> None:
    parser = argparse.ArgumentParser(description="导入演示账单 CSV 到本地账本")
    parser.add_argument("--dry-run", action="store_true", help="只解析不写入")
    parser.add_argument("--include-pending", action="store_true", help="连 pending 草稿一起导入")
    args = parser.parse_args()

    rows = load_rows(args.include_pending)
    print(f"后端：{base_url()}")
    print(f"待导入：{len(rows)} 条" + ("（dry-run，不写入）" if args.dry_run else ""))

    succeeded = sum(import_one(row, args.dry_run) for row in rows)
    print(f"\n结果：成功 {succeeded} / {len(rows)}")

    if not args.dry_run and succeeded:
        print("可在工作台分析台查看统计，或用 /llm/query 查账。")


if __name__ == "__main__":
    main()
