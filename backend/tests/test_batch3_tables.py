"""Batch 3, task 8: Companies, Apps, Keys tables and their rules."""
from decimal import Decimal

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from app.main import create_app
from app.settings import ModelConfig, ModelPrice, Settings
from tests.conftest import TEST_DATABASE_URL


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
            await conn.execute(text("INSERT INTO keys (key, app_id) VALUES ('x', 999)"))


async def test_second_working_key_for_same_app_is_refused(engine):
    async with engine.begin() as conn:
        app_id = await _add_app(conn, "App 1")
        await conn.execute(text("INSERT INTO keys (key, app_id) VALUES ('a', :a)"), {"a": app_id})
    with pytest.raises(IntegrityError):
        async with engine.begin() as conn:
            await conn.execute(text("INSERT INTO keys (key, app_id) VALUES ('b', :a)"), {"a": app_id})


async def test_new_working_key_allowed_after_old_one_is_cancelled(engine):
    async with engine.begin() as conn:
        app_id = await _add_app(conn, "App 1")
        await conn.execute(
            text("INSERT INTO keys (key, app_id, cancelled) VALUES ('a', :a, true)"), {"a": app_id}
        )
        await conn.execute(text("INSERT INTO keys (key, app_id) VALUES ('b', :a)"), {"a": app_id})
        count = await conn.scalar(text("SELECT count(*) FROM keys WHERE app_id = :a"), {"a": app_id})
    assert count == 2


async def test_new_app_and_key_start_not_deleted_and_not_cancelled(engine):
    async with engine.begin() as conn:
        app_id = await _add_app(conn, "App 1")
        await conn.execute(text("INSERT INTO keys (key, app_id) VALUES ('a', :a)"), {"a": app_id})
        deleted = await conn.scalar(text("SELECT deleted FROM apps WHERE id = :a"), {"a": app_id})
        cancelled = await conn.scalar(text("SELECT cancelled FROM keys WHERE app_id = :a"), {"a": app_id})
    assert deleted is False
    assert cancelled is False


def _settings() -> Settings:
    p = ModelPrice(input_per_1m=Decimal("1"), output_per_1m=Decimal("1"))

    def m(name, company, backup):
        return ModelConfig(name=name, company=company, backup_model=backup, real_price=p, demo_price=p)

    return Settings(
        company_name="Veridian Insights",
        port=8000,
        database_url=TEST_DATABASE_URL,
        models={
            "gpt-4.1-nano": m("gpt-4.1-nano", "openai", "claude-haiku-5-5"),
            "claude-haiku-5-5": m("claude-haiku-5-5", "anthropic", "gpt-4.1-nano"),
            "northwind-1": m("northwind-1", "northwind", "gpt-4.1-nano"),
        },
    )


async def _start_once():
    app = create_app(_settings())
    async with app.router.lifespan_context(app):
        pass


async def test_companies_are_filled_from_settings_on_startup(engine):
    await _start_once()
    async with engine.connect() as conn:
        rows = (await conn.execute(text("SELECT name, is_down FROM companies ORDER BY name"))).all()
    assert [tuple(r) for r in rows] == [("anthropic", False), ("northwind", False), ("openai", False)]


async def test_restart_does_not_duplicate_companies_or_reset_outage_switch(engine):
    await _start_once()
    async with engine.begin() as conn:
        await conn.execute(text("UPDATE companies SET is_down = true WHERE name = 'openai'"))
    await _start_once()
    async with engine.connect() as conn:
        count = await conn.scalar(text("SELECT count(*) FROM companies"))
        down = await conn.scalar(text("SELECT is_down FROM companies WHERE name = 'openai'"))
    assert count == 3
    assert down is True
