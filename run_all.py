"""One-command launcher for the integrated ledger workbench.

Starts both processes locally:
  * FastAPI backend on 0.0.0.0:8001 (SQLite + OCR/ASR + rule-based AI fallback)
  * NiceGUI frontend on 0.0.0.0:8080 (chat, analysis, upload)

The frontend switches are enabled by default here so the two processes form one
runnable chain. Override any of them with environment variables, e.g.::

    BACKEND_USE_CHAT=0 python run_all.py

No AI request is made unless DASHSCOPE_API_KEY is configured.
"""

from __future__ import annotations

import os
import signal
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent

env = os.environ.copy()
env.setdefault("BACKEND_BASE_URL", "http://127.0.0.1:8001")
env.setdefault("BACKEND_USE_STATS", "1")
env.setdefault("BACKEND_USE_CHAT", "1")
env.setdefault("BACKEND_USE_OCR", "1")

COMMANDS = [
    [
        sys.executable, "-m", "uvicorn", "main:app",
        "--app-dir", str(ROOT / "fastapi_backend"),
        "--host", "0.0.0.0", "--port", "8001",
    ],
    [
        sys.executable, str(ROOT / "app.py"),
        "--host", "0.0.0.0", "--port", "8080", "--no-open",
    ],
]

processes: list[subprocess.Popen] = []
stopping = False


def _stop(_signum, _frame) -> None:
    global stopping
    stopping = True
    for process in processes:
        if process.poll() is None:
            process.terminate()


def main() -> None:
    signal.signal(signal.SIGINT, _stop)
    signal.signal(signal.SIGTERM, _stop)

    for command in COMMANDS:
        processes.append(subprocess.Popen(command, cwd=str(ROOT), env=env))
        print("started:", " ".join(command), flush=True)

    try:
        while not stopping:
            for process in processes:
                code = process.poll()
                if code is not None:
                    raise SystemExit(f"进程提前退出（code={code}）：{' '.join(process.args)}")
            time.sleep(1)
    finally:
        for process in processes:
            if process.poll() is None:
                process.terminate()
        for process in processes:
            try:
                process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                process.kill()
        print("所有子进程已停止", flush=True)


if __name__ == "__main__":
    main()
