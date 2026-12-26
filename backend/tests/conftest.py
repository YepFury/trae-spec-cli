from __future__ import annotations

import os
import shutil
from pathlib import Path

# Configure deterministic test environment BEFORE importing app modules.
_BASE = Path(__file__).resolve().parents[1]
_DATA = _BASE / "data"
_DATA.mkdir(parents=True, exist_ok=True)
_DB_FILE = _DATA / "test_learning_assistant.db"
for suffix in ("", "-wal", "-shm", "-journal"):
    p = Path(str(_DB_FILE) + suffix)
    if p.exists():
        p.unlink()
for d in (_DATA / "test_uploads", _DATA / "test_reports"):
    if d.exists():
        shutil.rmtree(d, ignore_errors=True)

os.environ.setdefault("APP_ENV", "test")
os.environ["DATABASE_URL"] = "sqlite:///./data/test_learning_assistant.db"
os.environ["UPLOAD_DIR"] = "./data/test_uploads"
os.environ["REPORT_DIR"] = "./data/test_reports"
os.environ["ENCRYPTION_KEY"] = "unit-test-encryption-key"
os.environ["ADMIN_USERNAME"] = "admin"
os.environ["ADMIN_INITIAL_PASSWORD"] = "ChangeMe123!"
os.environ["TASK_RUN_MODE"] = "sync"
os.environ["PII_MASKING_ENABLED"] = "true"
os.environ["TRUST_PROXY_HEADERS"] = "false"

import httpx  # noqa: E402
import pytest_asyncio  # noqa: E402

from app import ai_engine  # noqa: E402
from app.core.logging import clear_alerts  # noqa: E402
from app.db.base import Base  # noqa: E402
from app.db.init_db import seed_admin  # noqa: E402
from app.db.session import engine  # noqa: E402
from app.main import app  # noqa: E402


@pytest_asyncio.fixture(autouse=True)
async def reset_database():
    ai_engine.reset_circuits()
    clear_alerts()
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)
    await seed_admin()
    yield


@pytest_asyncio.fixture
async def client(reset_database):
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as ac:
        yield ac
