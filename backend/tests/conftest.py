from argparse import Namespace
from pathlib import Path

from alembic import command
from alembic.config import Config
from cryptography.fernet import Fernet
import pytest
from sqlalchemy import text

from app.db import create_engine_for_url
from app.key_lock import lock_key, make_key

TEST_DATABASE_URL = "postgresql+asyncpg://sanjeev@localhost:5432/llm_gateway_test"
BACKEND_DIR = Path(__file__).resolve().parents[1]


def _alembic(action: str, target: str) -> None:
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    cfg.cmd_opts = Namespace(x=[f"db_url={TEST_DATABASE_URL}"])
    getattr(command, action)(cfg, target)


@pytest.fixture(scope="session", autouse=True)
def test_database_tables():
    """Build the test database's tables from scratch, once per test run."""
    _alembic("downgrade", "base")
    _alembic("upgrade", "head")
    yield


@pytest.fixture
def key_secret(monkeypatch):
    secret = Fernet.generate_key().decode()
    monkeypatch.setenv("GATEWAY_KEY_SECRET", secret)
    return secret


@pytest.fixture
async def engine():
    eng = create_engine_for_url(TEST_DATABASE_URL)
    async with eng.begin() as conn:
        await conn.execute(text("TRUNCATE parts, requests, keys, apps, companies RESTART IDENTITY CASCADE"))
    yield eng
    await eng.dispose()


@pytest.fixture
async def app_key(engine, key_secret):
    """An app called "Survey chat" with one working key. Gives the readable key."""
    plain = make_key()
    async with engine.begin() as conn:
        app_id = await conn.scalar(text("INSERT INTO apps (name) VALUES ('Survey chat') RETURNING id"))
        await conn.execute(text("INSERT INTO keys (key, app_id) VALUES (:k, :a)"), {"k": lock_key(plain), "a": app_id})
    return plain
