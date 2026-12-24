"""Batch 3, task 8: the tables of providers, apps and keys, and their rules."""
import asyncio

import pytest
from sqlalchemy import make_url, text
from sqlalchemy.exc import IntegrityError

from tests.conftest import TEST_DATABASE_URL
from tests.helpers import make_settings, running_gateway


async def _add_app(conn, name: str) -> int:
    return await conn.scalar(text("INSERT INTO apps (name) VALUES (:n) RETURNING id"), {"n": name})


async def test_second_app_with_taken_name_is_refused(engine):
    async with engine.begin() as conn:
        await _add_app(conn, "App 1")
    with pytest.raises(IntegrityError):
        async with engine.begin() as conn:
            await _add_app(conn, "App 1")


async def test_key_for_app_that_does_not_exist_is_refused(engine):
    with pytest.raises(IntegrityError):
        async with engine.begin() as conn:
            await conn.execute(text("INSERT INTO gateway_keys (encrypted_key, app_id) VALUES ('x', 999)"))


async def test_second_working_key_for_same_app_is_refused(engine):
    async with engine.begin() as conn:
        app_id = await _add_app(conn, "App 1")
        await conn.execute(text("INSERT INTO gateway_keys (encrypted_key, app_id) VALUES ('a', :a)"), {"a": app_id})
    with pytest.raises(IntegrityError):
        async with engine.begin() as conn:
            await conn.execute(text("INSERT INTO gateway_keys (encrypted_key, app_id) VALUES ('b', :a)"), {"a": app_id})


async def test_new_working_key_allowed_after_old_one_is_cancelled(engine):
    async with engine.begin() as conn:
        app_id = await _add_app(conn, "App 1")
        await conn.execute(
            text("INSERT INTO gateway_keys (encrypted_key, app_id, is_cancelled) VALUES ('a', :a, true)"), {"a": app_id}
        )
        await conn.execute(text("INSERT INTO gateway_keys (encrypted_key, app_id) VALUES ('b', :a)"), {"a": app_id})
        count = await conn.scalar(text("SELECT count(*) FROM gateway_keys WHERE app_id = :a"), {"a": app_id})
    assert count == 2


async def test_new_app_and_key_start_not_deleted_and_not_cancelled(engine):
    async with engine.begin() as conn:
        app_id = await _add_app(conn, "App 1")
        await conn.execute(text("INSERT INTO gateway_keys (encrypted_key, app_id) VALUES ('a', :a)"), {"a": app_id})
        deleted = await conn.scalar(text("SELECT is_deleted FROM apps WHERE id = :a"), {"a": app_id})
        cancelled = await conn.scalar(text("SELECT is_cancelled FROM gateway_keys WHERE app_id = :a"), {"a": app_id})
    assert deleted is False
    assert cancelled is False


async def _start_once():
    async with running_gateway():
        pass


async def test_providers_are_filled_from_settings_on_startup(engine):
    await _start_once()
    async with engine.connect() as conn:
        rows = (await conn.execute(text("SELECT name, is_down FROM ai_providers ORDER BY name"))).all()
    assert [tuple(r) for r in rows] == [("anthropic", False), ("northwind", False), ("openai", False)]


async def test_restart_does_not_duplicate_providers_or_reset_outage_switch(engine):
    await _start_once()
    async with engine.begin() as conn:
        await conn.execute(text("UPDATE ai_providers SET is_down = true WHERE name = 'openai'"))
    await _start_once()
    async with engine.connect() as conn:
        count = await conn.scalar(text("SELECT count(*) FROM ai_providers"))
        down = await conn.scalar(text("SELECT is_down FROM ai_providers WHERE name = 'openai'"))
    assert count == 3
    assert down is True


async def _start_database_door(port: int = 0) -> asyncio.Server:
    """A port that leads to the test database. Closed, the database looks stopped."""
    database = make_url(TEST_DATABASE_URL)

    async def copy(reader, writer):
        while block := await reader.read(65536):
            writer.write(block)
        writer.close()

    async def connect(reader, writer):
        to_database = await asyncio.open_connection(database.host, database.port)
        await asyncio.gather(copy(reader, to_database[1]), copy(to_database[0], writer))

    return await asyncio.start_server(connect, "127.0.0.1", port)


async def test_providers_are_filled_once_the_database_is_back(engine, monkeypatch):
    monkeypatch.setattr("app.services.ai_providers.RETRY_SECONDS", 0.05)
    door = await _start_database_door()
    port = door.sockets[0].getsockname()[1]
    door.close()
    url = make_url(TEST_DATABASE_URL).set(host="127.0.0.1", port=port).render_as_string(hide_password=False)

    async with running_gateway(make_settings(database_url=url)) as client:
        assert (await client.get("/health")).json()["database"] == "down"
        door = await _start_database_door(port)
        async with asyncio.timeout(5):
            async with engine.connect() as conn:
                while await conn.scalar(text("SELECT count(*) FROM ai_providers")) < 3:
                    await asyncio.sleep(0.05)
        assert (await client.get("/health")).json()["database"] == "ok"
    door.close()
