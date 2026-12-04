"""整合測試：在本機 Postgres（make up）開一個臨時資料庫，套 migration 與模擬資料。沒有 Postgres 時跳過整合測試。"""

import os

os.environ["RAOZHA_CONFIG"] = ""  # 測試不讀本機的 config.yaml（要在匯入 raozha_api 之前）
import subprocess
import sys
import uuid
from pathlib import Path

import psycopg
import pytest

REPO = Path(__file__).resolve().parents[3]
ADMIN_URL = os.environ.get("RAOZHA_TEST_ADMIN_URL", "postgresql://raozha:raozha-dev@localhost:5432/postgres")
DB_NAME = f"raozha_api_test_{uuid.uuid4().hex[:8]}"
DB_OK = False


def _setup_db() -> bool:
    try:
        admin = psycopg.connect(ADMIN_URL, autocommit=True, connect_timeout=3)
    except psycopg.OperationalError:
        return False
    admin.execute(f"create database {DB_NAME}")
    admin.close()
    url = ADMIN_URL.rsplit("/", 1)[0] + "/" + DB_NAME
    seed = REPO / "db/seed/out/seed.sql"
    if not seed.exists():
        subprocess.run([sys.executable, str(REPO / "db/seed/generate.py")], check=True, capture_output=True)
    with psycopg.connect(url, autocommit=True) as c:
        for m in sorted((REPO / "db/migrations").glob("*.sql")):
            c.execute(m.read_text().split("-- migrate:down")[0])
        c.execute(seed.read_text())
    os.environ["RAOZHA_DATABASE_URL"] = url
    return True


# 必須在 import raozha_api（讀設定）之前完成
DB_OK = _setup_db()


def pytest_sessionfinish(session, exitstatus):
    if DB_OK:
        from raozha_api import repo

        repo.pool().close()
        with psycopg.connect(ADMIN_URL, autocommit=True) as c:
            c.execute(f"drop database if exists {DB_NAME} with (force)")


@pytest.fixture
def need_db():
    if not DB_OK:
        pytest.skip("Postgres 沒開（先 make up）")
