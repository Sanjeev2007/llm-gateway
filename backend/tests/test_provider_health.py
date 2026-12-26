"""Task 91: a provider keeps failing when its 5 newest tries all failed within the last 5 minutes."""
from datetime import datetime, timedelta

import pytest

from app.services.provider_health import provider_states
from tests.helpers import (
    StoppedClock,
    add_unusable_key,
    mark_down,
    queries_of,
    run_sql,
    running_gateway,
    send,
    sign_up,
)

NOW = datetime(2026, 12, 23, 12, 0).astimezone()
SECOND = timedelta(seconds=1)
MINUTE = timedelta(minutes=1)


@pytest.fixture
async def gateway(engine, key_secret):
    """For this gateway it's always noon."""
    async with running_gateway() as running:
        running.app.state.clock = StoppedClock(NOW)
        yield running


@pytest.fixture
async def tried(engine, key_secret):
    """Saves a try: how it failed (None: it was answered), and how long ago it ended."""
    app_id = await run_sql(engine, "INSERT INTO apps (name) VALUES ('Pilot') RETURNING id")
    request_id = await run_sql(
        engine,
        "INSERT INTO requests (request_code, gateway_key_id, status, prompt) VALUES ('pilot', :k, 'done', 'Hi')"
        " RETURNING id",
        k=await add_unusable_key(engine, app_id),
    )

    async def save(kind, ago, *, provider="openai", took=SECOND, crashed=False):
        await run_sql(
            engine,
            "INSERT INTO request_attempts (request_id, ai_provider_id, created_at, ended_at, is_failed, failure_kind)"
            " SELECT :r, id, :began, :ended, :failed, CAST(:kind AS request_attempt_failure_kind)"
            " FROM ai_providers WHERE name = :p",
            r=request_id,
            began=NOW - (ago or timedelta(0)) - took,
            ended=None if ago is None else NOW - ago,
            failed=crashed or kind is not None,
            kind=kind,
            p=provider,
        )

    return save


async def _states(gateway):
    async with gateway.app.state.session_factory() as session:
        return await provider_states(session, NOW)


async def _openai(gateway):
    return (await _states(gateway))["openai"]


async def test_5_failed_requests_make_the_fake_provider_failing_and_one_good_reply_ends_it(engine, app_key):
    async with running_gateway() as gateway:
        await sign_up(gateway)

        async def state():
            shown = (await gateway.get("/api/live-map")).json()["providers"]
            return {provider["name"]: provider["state"] for provider in shown}

        assert await state() == {"openai": "up", "anthropic": "up", "northwind": "up"}
        # Not retried, so each of these requests is one try.
        await gateway.put("/api/providers/northwind/mode", json={"mode": "too_many_requests"})
        for _ in range(4):
            await send(gateway, app_key)
        assert (await state())["northwind"] == "up"
        await send(gateway, app_key)
        assert await state() == {"openai": "up", "anthropic": "up", "northwind": "failing"}

        # It's still tried.
        await gateway.put("/api/providers/northwind/mode", json={"mode": "normal"})
        assert (await send(gateway, app_key)).status_code == 200
        assert (await state())["northwind"] == "up"


@pytest.mark.parametrize(("older", "state"), [(timedelta(0), "failing"), (timedelta(microseconds=1), "up")])
async def test_all_5_ended_within_the_last_5_minutes(gateway, tried, older, state):
    for number in range(4):
        await tried("hiccup", number * SECOND)
    await tried("silent", 5 * MINUTE + older)

    assert await _openai(gateway) == state


async def test_a_good_reply_before_the_5_changes_nothing(gateway, tried):
    await tried(None, MINUTE)
    for kind in ("hiccup", "too_fast", "out_of_money", "silent", "key_refused"):
        await tried(kind, SECOND)

    assert await _openai(gateway) == "failing"


async def test_a_try_is_as_new_as_its_end(gateway, tried):
    # It began before the others, and was answered after they had failed.
    for number in range(2, 7):
        await tried("hiccup", number * SECOND)
    await tried(None, SECOND, took=10 * MINUTE)

    assert await _openai(gateway) == "up"


async def test_a_try_that_is_still_running_does_not_count(gateway, tried):
    for number in range(5):
        await tried("hiccup", number * SECOND)
    await tried(None, None)

    assert await _openai(gateway) == "failing"


@pytest.mark.parametrize("left_out", [{"kind": "written_wrong"}, {"kind": None, "crashed": True}])
async def test_written_wrong_and_a_crash_of_the_gateway_neither_count_nor_end_it(gateway, tried, left_out):
    for _ in range(5):
        await tried(ago=SECOND, **left_out)
    assert await _openai(gateway) == "up"

    for _ in range(5):
        await tried("hiccup", MINUTE)
    assert await _openai(gateway) == "failing"


async def test_each_provider_has_its_own_tries_and_marked_down_wins(gateway, tried):
    for _ in range(5):
        await tried("hiccup", SECOND)
        await tried("hiccup", SECOND, provider="northwind")
    for _ in range(3):
        await tried("hiccup", SECOND, provider="anthropic")
    await mark_down(gateway, "openai")

    assert await _states(gateway) == {"openai": "down", "anthropic": "up", "northwind": "failing"}
    assert len(await queries_of(gateway, _states)) == 1

    await mark_down(gateway, "openai", down=False)
    assert await _openai(gateway) == "failing"
