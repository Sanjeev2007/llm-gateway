from argparse import Namespace
import asyncio
import os
from pathlib import Path
import smtplib
import time

from alembic import command
from alembic.config import Config
import asyncpg
from cryptography.fernet import Fernet
import httpx
import pytest
from sqlalchemy import make_url, text

from app.core.db import create_engine_for_url
from app.models import Base
from app.services.audit import add_audit_record
from scripts.seed import seed

# Agents that work at the same time each set their own, so they don't empty each other's tables.
TEST_DATABASE_URL = os.environ.get(
    "TEST_DATABASE_URL", "postgresql+asyncpg://sanjeev@localhost:5432/llm_gateway_test"
)
BACKEND_DIR = Path(__file__).resolve().parents[1]


async def _empty_database(database_url: str) -> None:
    """Make this database if it isn't there, and drop every table in it."""
    url = make_url(database_url)
    # The tests drop every table, so a real database's address must never get this far.
    if "test" not in (url.database or ""):
        raise RuntimeError(f"TEST_DATABASE_URL must name a test database, not '{url.database}'.")

    server = create_engine_for_url(url.set(database="postgres").render_as_string(hide_password=False))
    # PostgreSQL can't create a database inside a transaction.
    async with server.execution_options(isolation_level="AUTOCOMMIT").connect() as conn:
        found = await conn.scalar(text("SELECT 1 FROM pg_database WHERE datname = :name"), {"name": url.database})
        if not found:
            await conn.execute(text(f'CREATE DATABASE "{url.database}"'))
    await server.dispose()

    engine = create_engine_for_url(database_url)
    async with engine.begin() as conn:
        await conn.execute(text("DROP SCHEMA public CASCADE"))
        await conn.execute(text("CREATE SCHEMA public"))
    await engine.dispose()


def alembic_config(database_url: str) -> Config:
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    cfg.cmd_opts = Namespace(x=[f"db_url={database_url}"])
    return cfg


def build_tables(database_url: str, revision: str = "head") -> None:
    """Build the tables of this test database from scratch, as they are after this migration."""
    asyncio.run(_empty_database(database_url))
    command.upgrade(alembic_config(database_url), revision)


@pytest.fixture(scope="session", autouse=True)
def only_run_on_this_database():
    """Stop a second test run on the same test database: they would empty each other's tables, and fail in odd ways.

    PostgreSQL holds the lock for as long as the connection is open, so it ends with the run, however that ends."""
    url = make_url(TEST_DATABASE_URL)
    # Not in the test database itself: there, tests cut all connections.
    server = url.set(drivername="postgresql", database="postgres").render_as_string(hide_password=False)
    loop = asyncio.new_event_loop()
    connection = loop.run_until_complete(asyncpg.connect(server))
    take_lock = connection.fetchval("SELECT pg_try_advisory_lock(hashtext($1))", url.database)
    if not loop.run_until_complete(take_lock):
        pytest.exit(f"Another test run is using '{url.database}'. Wait for it, or set TEST_DATABASE_URL.", returncode=1)
    yield
    loop.run_until_complete(connection.close())
    loop.close()


@pytest.fixture(scope="session", autouse=True)
def test_database_tables(only_run_on_this_database):
    """Build the test database's tables from scratch, once per test run."""
    build_tables(TEST_DATABASE_URL)


@pytest.fixture(autouse=True)
def no_real_providers(monkeypatch):
    """No test reaches a real provider, even with real keys in .env: every real HTTP call is refused.
    A test that needs a provider puts a stand-in in the same place."""

    async def refuse(transport, request):
        raise AssertionError(f"a test tried to reach {request.url.host}")

    monkeypatch.setattr(httpx.AsyncHTTPTransport, "handle_async_request", refuse)


@pytest.fixture(autouse=True)
def no_real_emails(monkeypatch):
    """No test sends a real email, even with a real app password in .env: every mail server is refused.
    A test about emails puts a stand-in in smtplib (tests/helpers.py)."""
    # Blank and not removed: a gateway that a test starts as its own process inherits these, and .env doesn't
    # overrule a value that is set.
    monkeypatch.setenv("GMAIL_ADDRESS", "")
    monkeypatch.setenv("GMAIL_APP_PASSWORD", "")

    def refuse(smtp, host="", port=0, *args):
        raise AssertionError(f"a test tried to reach {host}")

    monkeypatch.setattr(smtplib.SMTP, "connect", refuse)


@pytest.fixture(autouse=True)
def no_wait_before_a_retry(monkeypatch):
    monkeypatch.setattr("app.services.next_try.RETRY_AFTER_SECONDS", 0)


@pytest.fixture
def berlin(monkeypatch):
    """The gateway's time zone for one test: its clocks go forward on 29 March 2026 and back on 25 October."""
    monkeypatch.setenv("TZ", "Europe/Berlin")
    time.tzset()
    yield
    monkeypatch.undo()
    time.tzset()


@pytest.fixture
def key_secret(monkeypatch):
    secret = Fernet.generate_key().decode()
    monkeypatch.setenv("GATEWAY_KEY_SECRET", secret)
    return secret


@pytest.fixture
async def engine():
    eng = create_engine_for_url(TEST_DATABASE_URL)
    async with eng.begin() as conn:
        tables = ", ".join(Base.metadata.tables)
        await conn.execute(text(f"TRUNCATE {tables} RESTART IDENTITY CASCADE"))
    yield eng
    await eng.dispose()


@pytest.fixture
async def app_key(engine, key_secret):
    """An app called "Survey chat" with one working key. Gives the readable key."""
    return await seed(engine, "Survey chat")


@pytest.fixture
def audit_fails(monkeypatch):
    """The database refuses the audit record of anything done to a key: it has no action."""
    monkeypatch.setattr(
        "app.services.keys.add_audit_record",
        lambda session, **filled: add_audit_record(session, **filled | {"action": None}),
    )
