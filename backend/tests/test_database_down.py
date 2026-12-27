"""Task 96: without its database the gateway sends nothing to a provider, and says why (US-NF3)."""
import asyncio
from decimal import Decimal
import time

import pytest
from sqlalchemy import event, make_url, text
from sqlalchemy.exc import DBAPIError, IntegrityError

from app.core.db import is_database_down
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
    sign_up,
    start_database_door,
)
from tests.test_next_try import only_request, reserve_of
from tests.test_streaming import events_in, words_in

DOWN = {"type": "database_down", "message": "the gateway's database is down, try again"}


class StoppableDatabase:
    """The test database, as a gateway sees it that a test can stop it for."""

    def __init__(self, engine) -> None:
        self.engine = engine
        self.port = 0
        self.answers = asyncio.Event()
        self.answers.set()

    @property
    def url(self) -> str:
        there = make_url(TEST_DATABASE_URL).set(host="127.0.0.1", port=self.port)
        return there.render_as_string(hide_password=False)

    async def start(self) -> None:
        self.door = await start_database_door(self.port, self.answers)
        self.port = self.door.sockets[0].getsockname()[1]

    async def stop(self) -> None:
        """No new connections, and the open ones break."""
        self.door.close()
        await run_sql(
            self.engine,
            "SELECT count(pg_terminate_backend(pid, 5000)) FROM pg_stat_activity"
            " WHERE datname = current_database() AND pid <> pg_backend_pid()",
        )

    async def hang(self) -> None:
        """The connections stay open, but it says nothing for 10 seconds. Not for ever, so that a test that waits for it
        fails and doesn't hang too."""
        self.answers.clear()
        asyncio.get_running_loop().call_later(10, self.answers.set)


@pytest.fixture
async def database(engine):
    stoppable = StoppableDatabase(engine)
    await stoppable.start()
    yield stoppable
    stoppable.answers.set()
    stoppable.door.close()


@pytest.fixture
def short_wait(monkeypatch):
    """The gateway waits 1 second for a statement, and not 10."""
    monkeypatch.setattr("app.main.STATEMENT_SECONDS", 1)


class StopsTheDatabase(FakeProvider):
    """The database goes away while this one answers: it does `how`."""

    def __init__(self, how, *chunks, error=None) -> None:
        super().__init__(*chunks, error=error)
        self.how = how

    async def stream_chat(self, model, messages, max_tokens=500):
        await self.how()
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
        answers.append(await client.get("/v1/default-model", headers={"Authorization": f"Bearer {app_key}"}))
        assert [(answer.status_code, answer.json()) for answer in answers] == [(503, {"error": DOWN})] * 4
        assert northwind.called is False

        await database.start()
        assert (await send(client, app_key)).status_code == 200
    assert await query_rows(engine, "SELECT status::text FROM requests") == [("done",), ("done",)]


async def test_a_real_app_is_answered_in_a_flood_and_no_burst_connects_anew(engine, app_key):
    """A new connection can't be opened in time while the event loop is busy with thousands of requests. So the gateway
    keeps the ones it has opened."""
    limits = "max_requests_per_minute = 1000, max_tokens_per_minute = 10000000, max_running_requests = 1000"
    await run_sql(engine, f"UPDATE apps SET {limits}")
    opened = []
    async with running_gateway() as client:
        event.listen(client.app.state.engine.sync_engine, "connect", lambda *_: opened.append(1))
        for burst in (1, 2):
            # 20 requests of the app among 2,000 made-up keys, all at once.
            keys = [app_key if number % 101 == 0 else f"gw_made_up_{burst}_{number}" for number in range(2020)]
            before = len(opened)
            answers = await asyncio.gather(*[send(client, key) for key in keys])
            assert [answer.status_code for key, answer in zip(keys, answers) if key == app_key] == [200] * 20

    assert len(opened) == before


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
    northwind = StopsTheDatabase(database.stop, ProviderChunk(text="Hello", tokens_in=1000, tokens_out=200))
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
        "northwind": StopsTheDatabase(
            database.stop, ProviderChunk(text="four5"), error=ProviderError("429", "too_fast")
        ),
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


@pytest.mark.parametrize("how", ["stop", "hang"])
async def test_a_streamed_reply_ends_as_a_complete_one_though_it_cannot_be_saved(
    engine, app_key, database, short_wait, how
):
    northwind = StopsTheDatabase(getattr(database, how), ProviderChunk(text="Hello"), ProviderChunk(text=" there"))
    async with running_gateway(make_settings(database_url=database.url), {"northwind": northwind}) as client:
        answer = await send(client, app_key, stream=True)

    events = events_in(answer.text)
    assert (words_in(events), events[-1]) == ("Hello there", "[DONE]")
    assert await only_request(engine) == ("started", None, None)


async def test_a_stream_that_breaks_off_while_it_is_down_ends_with_that_error(engine, app_key, database):
    northwind = StopsTheDatabase(database.stop, ProviderChunk(text="Hello"), error=ProviderError("500"))
    async with running_gateway(make_settings(database_url=database.url), {"northwind": northwind}) as client:
        answer = await send(client, app_key, stream=True)

    *pieces, error = events_in(answer.text)
    [(code,)] = await query_rows(engine, "SELECT request_code FROM requests")
    assert (words_in(pieces), error) == ("Hello", {"error": DOWN | {"request_id": code}})


async def test_a_database_that_hangs_counts_as_down_until_it_answers_again(engine, app_key, database, short_wait):
    northwind = answers_with(1, 1)
    async with running_gateway(make_settings(database_url=database.url), {"northwind": northwind}) as client:
        assert (await send(client, app_key)).status_code == 200  # so it has open connections
        northwind.called = False
        await database.hang()

        started = time.monotonic()
        answer = await send(client, app_key)
        assert time.monotonic() - started < 6
        assert (answer.status_code, answer.json()) == (503, {"error": DOWN})
        assert northwind.called is False

        database.answers.set()
        assert (await send(client, app_key)).status_code == 200


async def test_a_reply_is_not_lost_when_the_database_hangs_meanwhile(engine, app_key, database, short_wait):
    northwind = StopsTheDatabase(database.hang, ProviderChunk(text="Hello", tokens_in=1000, tokens_out=200))
    async with running_gateway(make_settings(database_url=database.url), {"northwind": northwind}) as client:
        response = await send(client, app_key)

    assert response.status_code == 200
    assert response.json()["choices"][0]["message"]["content"] == "Hello"
    assert await only_request(engine) == ("started", None, None)


async def test_a_pages_statement_that_takes_too_long_leaves_no_broken_connection(engine, app_key, short_wait):
    async with running_gateway() as client, engine.connect() as other:
        await sign_up(client)
        # The lock ends by itself, so that a page that waits for it fails this test and doesn't hang.
        await other.execute(text("SET LOCAL idle_in_transaction_session_timeout = '10s'"))
        await other.execute(text("LOCK TABLE requests IN ACCESS EXCLUSIVE MODE"))
        with pytest.raises(TimeoutError):
            await client.get("/api/requests")
        waiting = "SELECT count(*) FROM pg_stat_activity WHERE datname = current_database() AND wait_event_type = 'Lock'"
        assert await query_rows(engine, waiting) == [(0,)]  # PostgreSQL has stopped it too

        await other.rollback()
        for _ in range(3):
            assert (await client.get("/api/requests")).status_code == 200


@pytest.mark.parametrize(
    ("code", "down"), [("08006", True), ("08P01", True), ("57P03", True), ("53300", True), ("23514", False)]
)
async def test_the_codes_that_mean_it_cannot_be_used(engine, code, down):
    with pytest.raises(DBAPIError) as error:
        await run_sql(engine, f"DO $$ BEGIN RAISE EXCEPTION USING ERRCODE = '{code}'; END $$")
    assert is_database_down(error.value) is down


async def test_any_other_error_of_the_database_is_not_called_down(engine, app_key):
    await run_sql(engine, "ALTER TABLE request_attempts ADD CONSTRAINT no_tries CHECK (false) NOT VALID")
    try:
        async with running_gateway() as client:
            with pytest.raises(IntegrityError):
                await send(client, app_key)
    finally:
        await run_sql(engine, "ALTER TABLE request_attempts DROP CONSTRAINT no_tries")
    assert await budget_money(engine, "northwind") == (Decimal(0), 0)
