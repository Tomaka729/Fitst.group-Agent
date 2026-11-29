"""Offline error-branch test for the LLM endpoints.

A placeholder key enables the AI branch, but both model calls are mocked to
raise, so no external request is ever made.
"""

import os
import tempfile
from pathlib import Path
from unittest.mock import patch

import httpx
from fastapi.testclient import TestClient
from openai import APIConnectionError

os.environ["FINANCE_DB_PATH"] = str(Path(tempfile.gettempdir()) / "llm_errors_test.db")
os.environ.pop("DASHSCOPE_API_KEY", None)

import main  # noqa: E402

client = TestClient(main.app)

error = APIConnectionError(request=httpx.Request("POST", "https://example.com"))
fake_key = {"DASHSCOPE_API_KEY": "sk-offline-placeholder-for-error-test"}

with patch.dict(os.environ, fake_key):
    with patch("main.parse_bill", side_effect=error):
        response = client.post("/llm/recognize", json={"text": "昨天吃饭花了25元"})
        print("智能记账异常测试：", response.status_code, response.json())
        assert response.status_code == 502
        assert response.json()["success"] is False

    with patch("main.llm_parse_query", side_effect=error):
        response = client.post("/llm/query", json={"text": "这个月花了多少钱"})
        print("智能查账异常测试：", response.status_code, response.json())
        assert response.status_code == 502
        assert response.json()["success"] is False

print("全部异常测试通过！")
