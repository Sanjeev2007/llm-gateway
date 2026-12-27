"""Task 91: a provider keeps failing when its 5 newest tries all failed within the last 5 minutes. Task 93: since when
a provider has been in its state."""
from datetime import datetime, timedelta

import pytest

from app.services.provider_health import provider_states, states_since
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


async def _since(gateway):
    async with gateway.app.state.session_factory() as session:
        return await states_since(session, await provider_states(session, NOW), NOW)


async def test_failing_since_its_first_failed_try_after_its_last_good_one(gateway, tried):
    await tried("hiccup", 30 * MINUTE)  # before the good one: another run
    await tried(None, 20 * MINUTE)
    await tried("written_wrong", 15 * MINUTE)  # the app's mistake
    await tried(None, None, crashed=True)  # no kind: the gateway crashed during it
    await tried("hiccup", 10 * MINUTE)  # older than 5 minutes, and still the run's first
    for seconds in range(1, 6):
        await tried("silent", seconds * SECOND)
    await tried(None, MINUTE, provider="anthropic")

    assert await _since(gateway) == {"openai": NOW - 10 * MINUTE}


async def test_failing_since_its_first_try_when_none_was_ever_good(gateway, tried):
    for minutes in range(1, 6):
        await tried("hiccup", minutes * timedelta(seconds=30))

    assert await _since(gateway) == {"openai": NOW - timedelta(seconds=150)}


async def test_a_failure_from_days_ago_is_not_when_it_began(gateway, tried):
    await tried("hiccup", timedelta(days=3))
    for seconds in range(1, 6):
        await tried("hiccup", seconds * SECOND)

    assert await _since(gateway) == {"openai": NOW - 5 * SECOND}


async def test_failing_for_over_an_hour_gives_a_time_over_an_hour_ago(gateway, tried):
    for ago in [timedelta(days=1), 90 * MINUTE, 30 * MINUTE]:
        await tried("hiccup", ago)
    for seconds in range(1, 6):
        await tried("hiccup", seconds * SECOND)

    assert await _since(gateway) == {"openai": NOW - 90 * MINUTE}


async def test_a_mark_down_and_up_starts_failing_anew(gateway, tried):
    await sign_up(gateway)
    await tried("hiccup", 30 * MINUTE)
    for way, ago in [("down", 20 * MINUTE), ("up", 10 * MINUTE)]:
        gateway.app.state.clock = StoppedClock(NOW - ago)
        assert (await gateway.post(f"/api/providers/openai/{way}")).status_code == 200
    for seconds in range(1, 6):
        await tried("hiccup", seconds * SECOND)

    assert await _since(gateway) == {"openai": NOW - 5 * SECOND}


async def test_marked_down_and_up_since_the_audits_newest_record_of_it(gateway):
    await sign_up(gateway)

    async def switch(way, when):
        gateway.app.state.clock = StoppedClock(when)
        assert (await gateway.post(f"/api/providers/openai/{way}")).status_code == 200

    assert await _since(gateway) == {}
    await switch("down", NOW - 3 * MINUTE)
    assert await _since(gateway) == {"openai": NOW - 3 * MINUTE}
    await switch("up", NOW - 2 * MINUTE)
    assert await _since(gateway) == {"openai": NOW - 2 * MINUTE}
    await switch("down", NOW - MINUTE)
    assert await _since(gateway) == {"openai": NOW - MINUTE}


async def test_up_without_ever_being_marked_has_no_since(gateway, tried):
    await tried(None, MINUTE)

    assert await _since(gateway) == {}


async def test_since_takes_the_same_queries_however_many_providers_fail(engine, gateway, tried):
    for _ in range(5):
        await tried("hiccup", MINUTE)
    one = await queries_of(gateway, _since)
    for _ in range(5):
        await tried("hiccup", MINUTE, provider="anthropic")

    assert len(await queries_of(gateway, _since)) == len(one)
