"""Task 96: without its database the gateway sends nothing to a provider, and says why (US-NF3)."""
from decimal import Decimal
import time

import pytest
from sqlalchemy import make_url
from sqlalchemy.exc import IntegrityError

from app.services import gateway
from app.services.providers.base import ProviderChunk, ProviderError
from tests.conftest import TEST_DATABASE_URL
from tests.helpers import (
    FakeProvider,
    add_budget,
    answers_with,
    budget_money,
    make_settings,
    post_chat,
    query_rows,
    run_sql,
    running_gateway,
    send,
    start_database_door,
)
from tests.test_next_try import only_request, reserve_of

DOWN = {"type": "database_down", "message": "the gateway's database is down, try again"}


class StoppableDatabase:
    """The test database, as a gateway sees it that a test can stop it for."""

    def __init__(self, engine) -> None:
        self.engine = engine
        self.port = 0

    @property
    def url(self) -> str:
        there = make_url(TEST_DATABASE_URL).set(host="127.0.0.1", port=self.port)
        return there.render_as_string(hide_password=False)

    async def start(self) -> None:
        self.door = await start_database_door(self.port)
        self.port = self.door.sockets[0].getsockname()[1]

    async def stop(self) -> None:
        """No new connections, and the open ones break."""
        self.door.close()
        await run_sql(
            self.engine,
            "SELECT count(pg_terminate_backend(pid, 5000)) FROM pg_stat_activity"
            " WHERE datname = current_database() AND pid <> pg_backend_pid()",
        )


@pytest.fixture
async def database(engine):
    stoppable = StoppableDatabase(engine)
    await stoppable.start()
    yield stoppable
    stoppable.door.close()


class StopsTheDatabase(FakeProvider):
    """The database goes away while this one answers."""

    def __init__(self, database, *chunks, error=None) -> None:
        super().__init__(*chunks, error=error)
        self.database = database

    async def stream_chat(self, model, messages, max_tokens=500):
        await self.database.stop()
        async for chunk in super().stream_chat(model, messages, max_tokens):
            yield chunk


async def test_nothing_is_sent_while_it_is_down_and_the_next_request_after_it_works(engine, app_key, database):
    northwind = answers_with(1, 1)
    async with running_gateway(make_settings(database_url=database.url), {"northwind": northwind}) as client:
        assert (await send(client, app_key)).status_code == 200  # so it has open connections
        northwind.called = False
        await database.stop()

        started = time.monotonic()
        # Also a request that would be refused: that can't be saved either.
        answers = [await send(client, app_key), await send(client, "gw_made_up"), await post_chat(client, app_key)]
        assert time.monotonic() - started < 5
        assert [(answer.status_code, answer.json()) for answer in answers] == [(503, {"error": DOWN})] * 3
        assert northwind.called is False

        await database.start()
        assert (await send(client, app_key)).status_code == 200
    assert await query_rows(engine, "SELECT status::text FROM requests") == [("done",), ("done",)]


async def test_nothing_is_sent_if_it_goes_away_while_the_request_is_saved(engine, app_key, database, monkeypatch):
    save_try = gateway.start_attempt

    async def goes_away_first(*args, **kwargs):
        await database.stop()
        return await save_try(*args, **kwargs)

    monkeypatch.setattr(gateway, "start_attempt", goes_away_first)
    northwind = FakeProvider()
    async with running_gateway(make_settings(database_url=database.url), {"northwind": northwind}) as client:
        response = await send(client, app_key)

    assert (response.status_code, response.json()) == (503, {"error": DOWN})
    assert northwind.called is False
    assert await query_rows(engine, "SELECT id FROM requests") == []
    assert await budget_money(engine, "northwind") == (0, 0)


async def test_a_reply_is_not_lost_and_the_next_start_gives_its_money_back(
    engine, app_key, database, monkeypatch, caplog
):
    monkeypatch.setattr(gateway.log, "disabled", False)  # Alembic, which made the test tables, turned it off
    northwind = StopsTheDatabase(database, ProviderChunk(text="Hello", tokens_in=1000, tokens_out=200))
    async with running_gateway(make_settings(database_url=database.url), {"northwind": northwind}) as client:
        response = await send(client, app_key)

    assert response.status_code == 200
    assert response.json()["choices"][0]["message"]["content"] == "Hello"
    assert response.json()["usage"]["total_tokens"] == 1200
    assert f"{response.json()['id']}: answered by northwind-1 with 1000 tokens in and 200 out" in caplog.text
    assert await only_request(engine) == ("started", None, None)
    assert await budget_money(engine, "northwind") == (0, reserve_of("northwind-1"))

    async with running_gateway():
        pass
    assert await only_request(engine) == ("failed", "gateway crashed", None)
    assert await budget_money(engine, "northwind") == (0, 0)


async def test_after_a_failed_try_nothing_more_is_sent(engine, app_key, database, monkeypatch, caplog):
    monkeypatch.setattr(gateway.log, "disabled", False)
    await add_budget(engine, "openai")
    providers = {
        "northwind": StopsTheDatabase(database, ProviderChunk(text="four5"), error=ProviderError("429", "too_fast")),
        "openai": FakeProvider(),
    }
    async with running_gateway(make_settings(database_url=database.url), providers) as client:
        response = await send(client, app_key)

    # This one was saved when it began, so the app gets its ID.
    [(code,)] = await query_rows(engine, "SELECT request_code FROM requests")
    assert (response.status_code, response.json()) == (503, {"error": DOWN | {"request_id": code}})
    assert providers["openai"].called is False
    assert f"{code}: northwind failed (too_fast, 1 tokens in and 2 out): 429" in caplog.text
    assert await budget_money(engine, "northwind") == (0, reserve_of("northwind-1"))


async def test_any_other_error_of_the_database_is_not_called_down(engine, app_key):
    await run_sql(engine, "ALTER TABLE request_attempts ADD CONSTRAINT no_tries CHECK (false) NOT VALID")
    try:
        async with running_gateway() as client:
            with pytest.raises(IntegrityError):
                await send(client, app_key)
    finally:
        await run_sql(engine, "ALTER TABLE request_attempts DROP CONSTRAINT no_tries")
    assert await budget_money(engine, "northwind") == (Decimal(0), 0)
