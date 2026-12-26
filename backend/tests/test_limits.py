"""Where an app's limits are checked: after the key, with the app's row locked, before the budget."""
import asyncio
from datetime import datetime, timedelta

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from app.core.errors import too_many_requests
from app.core.key_lock import make_key
from app.core.settings import ReplyTimeouts
from scripts.seed import seed
from tests.helpers import (
    FakeProvider,
    StoppedClock,
    add_unusable_key,
    answers_with,
    budget_money,
    make_settings,
    query_rows,
    refusal_of,
    run_sql,
    running_gateway,
    save_key,
    send,
    sign_up,
    viewer_of,
    wait_for_blocked,
)


async def _is_locked(engine, query) -> bool:
    """Whether another connection would have to wait for this lock."""
    async with engine.connect() as other:
        try:
            await other.execute(text(f"{query} NOWAIT"))
        except DBAPIError as error:
            assert "could not obtain lock" in str(error)
            return True
    return False


async def test_the_limits_are_checked_with_the_app_locked_and_its_budget_not_yet(engine, app_key, monkeypatch):
    seen = {}

    async def look(session, app_id, *_):
        seen["app_id"] = app_id
        seen["app_locked"] = await _is_locked(engine, "SELECT id FROM apps FOR NO KEY UPDATE")
        # What saving a row that points at the app takes, such as an audit record.
        seen["rows_can_point_at_the_app"] = not await _is_locked(engine, "SELECT id FROM apps FOR KEY SHARE")
        seen["budget_locked"] = await _is_locked(engine, "SELECT id FROM budgets FOR UPDATE")

    monkeypatch.setattr("app.services.gateway.check_limits", look)
    async with running_gateway() as client:
        answer = await send(client, app_key)

    assert answer.status_code == 200, answer.json()
    assert seen == {"app_id": 1, "app_locked": True, "rows_can_point_at_the_app": True, "budget_locked": False}


async def test_a_request_over_a_limit_is_refused_and_nothing_is_reserved(engine, app_key, monkeypatch):
    async def refuse(*_):
        raise too_many_requests("requests", 12)

    monkeypatch.setattr("app.services.gateway.check_limits", refuse)
    async with running_gateway() as client:
        answer = await send(client, app_key)

    assert (answer.status_code, answer.headers["Retry-After"]) == (429, "12")
    saved = "SELECT request_code, status::text, status_reason FROM requests"
    code = answer.json()["error"]["request_id"]
    assert await query_rows(engine, saved) == [(code, "refused", "too many requests: requests per minute")]
    assert await query_rows(engine, "SELECT id FROM request_attempts") == []
    assert await budget_money(engine, "northwind") == (0, 0)


# --- Task 74: requests per minute ---

# Today's, because the seeded app has a budget for this month.
NOON = datetime.now().astimezone().replace(hour=12, minute=0, second=0, microsecond=0)


@pytest.fixture
async def client(app_key):
    """A gateway whose clock stands still at noon until a test moves it."""
    async with running_gateway() as running:
        running.app.state.clock = StoppedClock(NOON)
        yield running


def _wait_until(client, seconds):
    """Move the gateway's clock to this many seconds after noon."""
    client.app.state.clock.time = NOON + timedelta(seconds=seconds)


async def _set_limits(engine, **limits):
    await run_sql(engine, f"UPDATE apps SET {', '.join(f'{name} = {limit}' for name, limit in limits.items())}")


async def _send_at(client, key, *moments):
    """Send one request at each of these moments, in seconds after noon. Gives the last answer."""
    for seconds in moments:
        _wait_until(client, seconds)
        answer = await send(client, key)
    return answer


def _over(which, seconds):
    """What an app gets over a limit per minute: number, type, message, hint and Retry-After."""
    wait = "1 second" if seconds == 1 else f"{seconds} seconds"
    message = f"too many requests: {which} per minute"
    return 429, "too_many_requests", message, f"Try again in {wait}.", str(seconds)


def _limit_refusal_of(answer):
    return *refusal_of(answer), answer.json()["error"]["hint"], answer.headers["Retry-After"]


async def test_the_4th_request_in_a_minute_is_refused_with_a_limit_of_3(client, engine, app_key):
    await _set_limits(engine, max_requests_per_minute=3)
    assert (await _send_at(client, app_key, 0, 10, 20)).status_code == 200
    money = await budget_money(engine, "northwind")

    assert _limit_refusal_of(await _send_at(client, app_key, 48)) == _over("requests", 12)
    assert await budget_money(engine, "northwind") == money


async def test_after_the_time_it_was_told_the_app_gets_an_answer(client, engine, app_key):
    await _set_limits(engine, max_requests_per_minute=3)
    await _send_at(client, app_key, 0, 10, 20)

    # Rounded up, so that whoever waits that long isn't refused again.
    assert _limit_refusal_of(await _send_at(client, app_key, 59.5)) == _over("requests", 1)
    assert (await _send_at(client, app_key, 60)).status_code == 200
    assert _limit_refusal_of(await _send_at(client, app_key, 61)) == _over("requests", 9)


async def test_refused_requests_do_not_count(client, engine, app_key):
    await _set_limits(engine, max_requests_per_minute=1)
    assert (await _send_at(client, app_key, 0, 15, 30, 45)).status_code == 429
    assert (await _send_at(client, app_key, 60)).status_code == 200


async def test_failed_requests_count(client, engine, app_key):
    await _set_limits(engine, max_requests_per_minute=1)
    client.app.state.providers["northwind"].mode = "written_wrong"
    await send(client, app_key)

    assert _limit_refusal_of(await send(client, app_key)) == _over("requests", 60)


async def test_another_app_still_gets_answers(client, engine, app_key):
    other_key = await seed(engine, "Other")
    await _set_limits(engine, max_requests_per_minute=1)
    await send(client, app_key)

    assert (await send(client, app_key)).status_code == 429
    assert (await send(client, other_key)).status_code == 200


async def test_a_new_key_does_not_start_a_new_minute(client, engine, app_key):
    await _set_limits(engine, max_requests_per_minute=1)
    await send(client, app_key)
    await run_sql(engine, "UPDATE gateway_keys SET is_cancelled = true")
    new_key = make_key()
    await save_key(engine, 1, new_key)

    assert (await send(client, new_key)).status_code == 429


async def test_a_lowered_limit_says_when_enough_requests_are_a_minute_old(client, engine, app_key):
    await _send_at(client, app_key, 0, 10, 20, 30)
    await _set_limits(engine, max_requests_per_minute=2)

    # Below 2 only once the one from second 20 is gone too.
    assert _limit_refusal_of(await _send_at(client, app_key, 40)) == _over("requests", 40)


async def test_a_clock_put_back_does_not_block_the_app(client, engine, app_key):
    await _set_limits(engine, max_requests_per_minute=1)
    await _send_at(client, app_key, 3600)

    assert (await _send_at(client, app_key, 0)).status_code == 200


# --- Task 75: tokens per minute ---


@pytest.fixture
def answers_with_30_tokens(client):
    client.app.state.providers["northwind"] = answers_with(10, 20)


@pytest.mark.usefixtures("answers_with_30_tokens")
async def test_an_app_at_its_tokens_is_refused_until_enough_are_a_minute_old(client, engine, app_key):
    await _set_limits(engine, max_tokens_per_minute=60)
    # The second one starts under the limit, and reaches it: tokens aren't known before the reply.
    assert (await _send_at(client, app_key, 0, 10)).status_code == 200

    assert _limit_refusal_of(await _send_at(client, app_key, 25)) == _over("tokens", 35)
    assert (await _send_at(client, app_key, 60)).status_code == 200
    assert _limit_refusal_of(await _send_at(client, app_key, 61)) == _over("tokens", 9)


@pytest.mark.usefixtures("answers_with_30_tokens")
async def test_under_its_tokens_an_app_gets_an_answer(client, engine, app_key):
    await _set_limits(engine, max_tokens_per_minute=61)
    assert (await _send_at(client, app_key, 0, 10, 20)).status_code == 200


@pytest.mark.usefixtures("answers_with_30_tokens")
async def test_one_request_over_the_limit_blocks_the_app_for_a_minute(client, engine, app_key):
    await _set_limits(engine, max_tokens_per_minute=1)
    await _send_at(client, app_key, 0)

    assert _limit_refusal_of(await _send_at(client, app_key, 1)) == _over("tokens", 59)
    assert (await _send_at(client, app_key, 60)).status_code == 200


@pytest.mark.usefixtures("answers_with_30_tokens")
async def test_another_apps_tokens_do_not_count(client, engine, app_key):
    other_key = await seed(engine, "Other")
    await _set_limits(engine, max_tokens_per_minute=30)
    await send(client, app_key)

    assert (await send(client, app_key)).status_code == 429
    assert (await send(client, other_key)).status_code == 200


async def test_tokens_count_from_when_the_try_ended(client, engine, app_key):
    class AnswersAfter50Seconds(FakeProvider):
        async def stream_chat(self, model, messages, max_tokens=500):
            _wait_until(client, 50)
            async for chunk in super().stream_chat(model, messages, max_tokens):
                yield chunk

    client.app.state.providers["northwind"] = AnswersAfter50Seconds(*answers_with(10, 20).chunks)
    await _set_limits(engine, max_tokens_per_minute=30)
    await _send_at(client, app_key, 0)

    # More than a minute after it was sent, but not after its reply.
    assert _limit_refusal_of(await _send_at(client, app_key, 70)) == _over("tokens", 40)
    assert (await _send_at(client, app_key, 110)).status_code == 200


# --- Task 76: requests at once ---

AT_ONCE = (429, "too_many_at_once", "too many at once, try again")


class AnswersOneByOne(FakeProvider):
    """Each reply waits until the test lets it through."""

    def __init__(self) -> None:
        super().__init__(*answers_with(1, 1).chunks)
        self._let_through = asyncio.Semaphore(0)

    def let_through(self, count):
        for _ in range(count):
            self._let_through.release()

    async def stream_chat(self, model, messages, max_tokens=500):
        await self._let_through.acquire()
        async for chunk in super().stream_chat(model, messages, max_tokens):
            yield chunk


async def test_of_6_at_the_same_moment_with_a_cap_of_5_one_is_refused(client, engine, app_key):
    provider = client.app.state.providers["northwind"] = AnswersOneByOne()
    async with asyncio.timeout(20):
        # All six wait for the app's row, so they really go for the five places together.
        async with engine.connect() as gate, engine.connect() as watcher:
            await gate.execute(text("SELECT id FROM apps FOR UPDATE"))
            running = [asyncio.create_task(send(client, app_key)) for _ in range(6)]
            await wait_for_blocked(watcher, running)
            await gate.rollback()

        [refused], waiting = await asyncio.wait(running, return_when=asyncio.FIRST_COMPLETED)
        assert refusal_of(refused.result()) == AT_ONCE
        assert refusal_of(await send(client, app_key)) == AT_ONCE  # so the other five all run

        provider.let_through(1)
        [finished], waiting = await asyncio.wait(waiting, return_when=asyncio.FIRST_COMPLETED)
        assert finished.result().status_code == 200
        provider.let_through(5)
        answers = [await send(client, app_key), *await asyncio.gather(*waiting)]
        assert [answer.status_code for answer in answers] == [200] * 5
    assert (await budget_money(engine, "northwind"))[1] == 0


async def test_another_apps_running_requests_do_not_count(client, engine, app_key):
    other_key = await seed(engine, "Other")
    await _set_limits(engine, max_running_requests=1)
    provider = client.app.state.providers["northwind"] = AnswersOneByOne()
    async with asyncio.timeout(20):
        running = asyncio.create_task(send(client, app_key))
        while not await query_rows(engine, "SELECT id FROM requests"):
            await asyncio.sleep(0.01)
        assert refusal_of(await send(client, app_key)) == AT_ONCE

        provider.let_through(2)
        assert (await send(client, other_key)).status_code == 200
        assert (await running).status_code == 200


async def test_a_request_that_could_not_be_saved_at_its_end_takes_a_place_for_5_minutes_only(client, engine, app_key):
    await _set_limits(engine, max_running_requests=1)
    await _send_at(client, app_key, 0)
    await run_sql(engine, "UPDATE requests SET status = 'started'")

    assert refusal_of(await _send_at(client, app_key, 299)) == AT_ONCE
    assert (await _send_at(client, app_key, 300)).status_code == 200


async def test_with_longer_timeouts_it_takes_that_place_for_longer(engine, app_key):
    """Or requests that are still running wouldn't count any more."""
    await _set_limits(engine, max_running_requests=1)
    async with running_gateway(make_settings(reply_timeouts=ReplyTimeouts(total=600))) as client:
        client.app.state.clock = StoppedClock(NOON)
        await _send_at(client, app_key, 0)
        await run_sql(engine, "UPDATE requests SET status = 'started'")

        assert refusal_of(await _send_at(client, app_key, 1800)) == AT_ONCE


# --- Task 94: the Live map's headroom ---


async def _headroom(client):
    return (await client.get("/api/live-map/headroom")).json()["apps"]


@pytest.fixture
async def signed_in(client):
    await sign_up(client)
    return client


async def _app_that_sent(engine, name, requests, *, limit=60, sent_at=NOON, status="done") -> int:
    """A new app with this many requests, saved as they are."""
    app_id = await run_sql(
        engine, "INSERT INTO apps (name, max_requests_per_minute) VALUES (:n, :l) RETURNING id", n=name, l=limit
    )
    key_id = await add_unusable_key(engine, app_id)
    await run_sql(
        engine,
        "INSERT INTO requests (request_code, gateway_key_id, status, prompt, created_at)"
        " SELECT gen_random_uuid()::text, :k, :st, 'Hi', :s FROM generate_series(1, :n)",
        k=key_id,
        st=status,
        s=sent_at,
        n=requests,
    )
    return app_id


async def test_headroom_of_30_of_60_requests(signed_in, engine):
    app_id = await _app_that_sent(engine, "Reports", 30)
    assert await _headroom(signed_in) == [{"id": app_id, "name": "Reports", "requests": 30, "limit": 60}]


async def test_headroom_names_the_5_closest_to_their_limit_the_closest_first(signed_in, engine):
    for name, requests, limit in [("a", 9, 10), ("b", 50, 100), ("c", 4, 4), ("d", 1, 100), ("e", 3, 6), ("f", 2, 3)]:
        await _app_that_sent(engine, name, requests, limit=limit)
    # "b" and "e" are both half way, so the busier one is first. "d" is 6th.
    assert [app["name"] for app in await _headroom(signed_in)] == ["c", "a", "f", "b", "e"]


@pytest.mark.parametrize(
    "sent_at, status, is_counted",
    [
        (NOON - timedelta(seconds=59), "done", True),
        (NOON - timedelta(seconds=60), "done", False),
        (NOON + timedelta(seconds=1), "done", False),
        (NOON, "failed", True),
        (NOON, "started", True),
        (NOON, "refused", False),
    ],
)
async def test_headroom_counts_what_the_limit_counts(signed_in, engine, sent_at, status, is_counted):
    await _app_that_sent(engine, "Reports", 1, sent_at=sent_at, status=status)
    assert [app["requests"] for app in await _headroom(signed_in)] == ([1] if is_counted else [])


async def test_headroom_is_full_when_the_app_is_refused(signed_in, engine, app_key):
    await _set_limits(engine, max_requests_per_minute=3)
    assert (await _send_at(signed_in, app_key, 0, 1, 2, 3)).status_code == 429
    assert [(app["requests"], app["limit"]) for app in await _headroom(signed_in)] == [(3, 3)]


async def test_headroom_leaves_out_deleted_apps(signed_in, engine):
    await _app_that_sent(engine, "Gone", 1)
    await run_sql(engine, "UPDATE apps SET is_deleted = true")
    assert await _headroom(signed_in) == []


async def test_a_viewer_may_ask_for_headroom_and_it_isnt_using_the_dashboard(signed_in, engine):
    last_used = "SELECT last_used_at FROM logins ORDER BY id"
    async with viewer_of(signed_in, engine) as viewer:
        before = await query_rows(engine, last_used)
        _wait_until(signed_in, 3600)
        assert (await viewer.get("/api/live-map/headroom")).status_code == 200
        assert await query_rows(engine, last_used) == before
