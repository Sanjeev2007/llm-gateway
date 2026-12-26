"""Task 152 (and before it a small part of 83 and 85): the request log of a timeframe added up, for all apps or one."""
import csv
from datetime import datetime, timedelta
from decimal import Decimal
import io
from uuid import uuid4

import pytest

from app.core.db import create_session_factory
from app.models import App, Request, RequestAttempt
from app.services import usage as usage_service
from tests.helpers import (
    add_unusable_key,
    another_browser,
    local,
    make_settings,
    queries_of,
    refusal_of,
    running_gateway,
    save_provider,
    send,
    sign_up,
    viewer_of,
)

NOW = datetime(2026, 12, 23, 12, 0).astimezone()
MONTH = timedelta(days=30)
MINUTE = timedelta(minutes=1)
NOTHING = {
    "requests": 0,
    "done": 0,
    "refused": 0,
    "failed": 0,
    "tokens_in": 0,
    "tokens_out": 0,
    "real_cost": "0.00",
    "demo_cost": "0.00",
    "median_ms": None,
    "p95_ms": None,
}
ADD_UP = [name for name in NOTHING if not name.endswith("_ms")]  # a reply time of many isn't a sum


@pytest.fixture
async def admin(engine, key_secret):
    """Raj's browser. He signed up first, so he's the admin."""
    async with running_gateway() as running:
        running.app.state.clock.now = lambda: NOW
        await sign_up(running)
        yield running


async def _save(engine, row):
    """Save this and give its id."""
    async with create_session_factory(engine)() as session, session.begin():
        session.add(row)
        await session.flush()
        return row.id


async def _add_app(engine, name, *, deleted=False):
    """An app with one key. Gives both ids."""
    app_id = await _save(engine, App(name=name, is_deleted=deleted))
    return app_id, await add_unusable_key(engine, app_id, cancelled=deleted)


def _attempt(tokens_in, tokens_out, real, demo=None, *, model=None, provider="openai", failed=False):
    """A try, and the provider it was at."""
    costs = {"real_cost": Decimal(real), "demo_cost": demo and Decimal(demo)}
    tokens = {"input_tokens": tokens_in, "output_tokens": tokens_out}
    return provider, RequestAttempt(created_at=NOW, model_name=model, is_failed=failed, **tokens, **costs)


def _unknown_try(**fields):
    """A try at OpenAI of which no model, tokens or cost is known."""
    return "openai", RequestAttempt(created_at=NOW, **fields)


async def _add_request(engine, key_id, status="done", *tries, sent_at=NOW, took=None, reason=None):
    """A request with these tries. `took` is after how many milliseconds its reply came."""
    async with create_session_factory(engine)() as session, session.begin():
        request = Request(
            request_code=str(uuid4()),
            gateway_key_id=key_id,
            status=status,
            status_reason=reason,
            prompt="Hi",
            created_at=sent_at,
            replied_at=None if took is None else sent_at + timedelta(milliseconds=took),
        )
        session.add(request)
        await session.flush()
        for provider, attempt in tries:
            attempt.request_id, attempt.ai_provider_id = request.id, await save_provider(session, provider)
            session.add(attempt)


async def _usage(browser, app_id=None, **asked):
    answer = await browser.get(f"/api/apps/{app_id}/usage" if app_id else "/api/usage", params=asked)
    assert answer.status_code == 200, answer.text
    return answer.json()


def _names(usage):
    return [row["app"] and row["app"]["name"] for row in usage["apps"]]


async def test_no_requests_give_zeros_and_no_rows(admin, engine):
    app_id, _ = await _add_app(engine, "Pilot")

    of_all, of_app = await _usage(admin), await _usage(admin, app_id)

    assert of_all.pop("apps") == []
    for usage in (of_all, of_app):
        assert [{**step, "starts_at": None} for step in usage.pop("series")] == [{"starts_at": None, **NOTHING}] * 31
        assert usage == {
            "price_list": "real",
            "step": "day",
            "total": NOTHING,
            "before": None,
            "models": [],
            "reasons": [],
        }


async def test_an_apps_row_is_its_requests_added_up(admin, engine):
    app_id, key = await _add_app(engine, "Pilot")
    failed_try = _unknown_try(is_failed=True)
    # Two attempts with the same numbers, which mustn't be taken for one.
    await _add_request(engine, key, "done", _attempt(100, 20, "0.25", "10"), _attempt(100, 20, "0.25", "10"), took=100)
    two_days_ago = NOW - timedelta(days=2)
    await _add_request(engine, key, "done", failed_try, _attempt(7, 3, "0.10", "4"), sent_at=two_days_ago, took=300)
    await _add_request(engine, key, "failed", _attempt(50, 0, "0.05", "2"), took=9000)
    await _add_request(engine, key, "refused")
    await _add_request(engine, key, "refused")
    await _add_request(engine, key, "started", _unknown_try())

    usage = await _usage(admin)

    [row] = usage["apps"]
    assert datetime.fromisoformat(row.pop("last_request")) == NOW
    assert row.pop("app") == {"id": app_id, "name": "Pilot", "deleted": False}
    assert row == usage["total"] == {
        "requests": 6,
        "done": 2,
        "refused": 2,
        "failed": 1,
        "tokens_in": 257,
        "tokens_out": 43,
        "real_cost": "0.65",
        "demo_cost": "26.00",
        # Of the two that were answered. Halfway between them, and 95% of the way.
        "median_ms": 200,
        "p95_ms": 290,
    }


async def test_without_a_timeframe_a_request_from_exactly_30_days_ago_counts_and_an_older_one_does_not(admin, engine):
    _, key = await _add_app(engine, "Pilot")
    _, old_key = await _add_app(engine, "Only older ones")
    just_outside = NOW - MONTH - timedelta(microseconds=1)
    await _add_request(engine, key, "done", _attempt(1, 1, "1"), sent_at=NOW - MONTH)
    await _add_request(engine, key, "done", _attempt(10, 10, "10"), sent_at=just_outside)
    await _add_request(engine, old_key, "done", _attempt(10, 10, "10"), sent_at=just_outside)

    usage = await _usage(admin)

    assert _names(usage) == ["Pilot"]
    assert (usage["total"]["requests"], usage["total"]["tokens_in"], usage["total"]["real_cost"]) == (1, 1, "1.00")
    assert datetime.fromisoformat(usage["apps"][0]["last_request"]) == NOW - MONTH


async def test_a_cancelled_key_counts_for_its_app(admin, engine):
    app_id, key = await _add_app(engine, "Pilot")
    old_key = await add_unusable_key(engine, app_id, cancelled=True)
    await _add_request(engine, key, "done", _attempt(1, 2, "1"))
    await _add_request(engine, old_key, "done", _attempt(10, 20, "10"))

    [row] = (await _usage(admin))["apps"]

    assert (row["requests"], row["tokens_in"], row["tokens_out"], row["real_cost"]) == (2, 11, 22, "11.00")


async def test_a_deleted_app_and_made_up_keys_count_and_the_total_is_the_sum_of_the_rows(admin, engine):
    _, key = await _add_app(engine, "Pilot")
    deleted_id, deleted_key = await _add_app(engine, "Old pilot", deleted=True)
    await _add_request(engine, key, "done", _attempt(1, 2, "0.1", "3"))
    await _add_request(engine, deleted_key, "done", _attempt(10, 20, "0.2", "5"))
    await _add_request(engine, None, "refused")
    await _add_request(engine, None, "refused")

    usage = await _usage(admin)

    assert usage["apps"][0]["app"] == {"id": deleted_id, "name": "Old pilot", "deleted": True}
    assert _names(usage) == ["Old pilot", "Pilot", None]
    assert [row["requests"] for row in usage["apps"]] == [1, 1, 2]
    for name in ADD_UP:
        assert Decimal(usage["total"][name]) == sum(Decimal(row[name]) for row in usage["apps"]), name


@pytest.mark.parametrize(
    ("price_list", "order"), [("real", ["b", "a", "C", "free", None]), ("demo", ["a", "C", "b", "free", None])]
)
async def test_the_highest_cost_on_the_list_in_use_comes_first_then_the_name(engine, key_secret, price_list, order):
    async with running_gateway(make_settings(price_list=price_list)) as running:
        await sign_up(running)
        now = running.app.state.clock.now()
        await _add_request(engine, None, "refused", sent_at=now)
        for name, real, demo in (("free", "0", "0"), ("C", "1", "9"), ("a", "1", "9"), ("b", "2", "8")):
            _, key = await _add_app(engine, name)
            await _add_request(engine, key, "done", _attempt(1, 1, real, demo), sent_at=now)

        usage = await _usage(running)

    assert usage["price_list"] == price_list
    assert _names(usage) == order


async def test_tiny_costs_are_text_with_every_decimal(admin, engine):
    _, key = await _add_app(engine, "Pilot")
    for _ in range(2):
        await _add_request(engine, key, "done", _attempt(1, 0, "0.0000001", "0.00005"))

    usage = await _usage(admin)

    for numbers in (usage["total"], usage["apps"][0]):
        assert (numbers["real_cost"], numbers["demo_cost"]) == ("0.0000002", "0.0001")


async def test_requests_sent_through_the_gateway_show_up(engine, app_key):
    async with running_gateway(make_settings(price_list="demo")) as running:
        await sign_up(running)
        await send(running, app_key)
        await send(running, "gw_made_up")
        [logged, _] = sorted(
            (await running.get("/api/requests")).json()["requests"], key=lambda row: row["status"]
        )

        usage = await _usage(running)

    assert _names(usage) == ["Survey chat", None]
    assert {name: usage["total"][name] for name in ("requests", "done", "refused", "failed")} == {
        "requests": 2,
        "done": 1,
        "refused": 1,
        "failed": 0,
    }
    for name in ("tokens_in", "tokens_out", "real_cost", "demo_cost"):
        assert usage["total"][name] == logged[name] != NOTHING[name]


async def test_a_viewer_sees_the_same_and_others_are_refused(admin, engine):
    app_id, key = await _add_app(engine, "Pilot")
    await _add_request(engine, key, "done", _attempt(1, 1, "1"))

    async with viewer_of(admin, engine) as viewer:
        assert await _usage(viewer) == await _usage(admin)
        assert await _usage(viewer, app_id) == await _usage(admin, app_id)
    async with another_browser(admin) as stranger:
        assert refusal_of(await stranger.get("/api/usage"))[:2] == (401, "not_logged_in")
        await sign_up(stranger, "Lea", "lea@example.com")
        assert refusal_of(await stranger.get("/api/usage"))[:2] == (403, "waiting")


async def test_more_apps_days_and_models_take_no_more_queries(admin, engine):
    for_none = len(await queries_of(admin, _usage))
    for days, name in enumerate(("One", "Two", "Three")):
        _, key = await _add_app(engine, name)
        await _add_request(engine, key, "done", _attempt(1, 1, "1", model=name), sent_at=NOW - timedelta(days=days))

    assert len(await queries_of(admin, _usage)) == for_none


def _starts(usage):
    return [datetime.fromisoformat(step["starts_at"]) for step in usage["series"]]


def _by_start(usage, name):
    """This number of every step that has one, by when the step starts."""
    return {start: step[name] for start, step in zip(_starts(usage), usage["series"], strict=True) if step[name]}


@pytest.mark.parametrize(
    ("asked", "step", "first", "second", "steps"),
    [
        ({"timeframe": "hour"}, "5-minutes", local(2026, 12, 23, 11), local(2026, 12, 23, 11, 5), 12),
        ({"timeframe": "day"}, "hour", local(2026, 12, 22, 12), local(2026, 12, 22, 13), 24),
        ({"timeframe": "3-days"}, "hour", local(2026, 12, 20, 12), local(2026, 12, 20, 13), 72),
        ({"timeframe": "week"}, "day", local(2026, 12, 16), local(2026, 12, 17), 8),
        ({"timeframe": "month"}, "day", local(2026, 11, 23), local(2026, 11, 24), 31),
        ({"from": "2026-12-01", "to": "2026-12-03"}, "hour", local(2026, 12, 1), local(2026, 12, 1, 1), 72),
        ({"from": "2026-12-01", "to": "2026-12-04"}, "day", local(2026, 12, 1), local(2026, 12, 2), 4),
        # 120 days, and one more.
        ({"from": "2026-01-01", "to": "2026-04-30"}, "day", local(2026, 1, 1), local(2026, 1, 2), 120),
        ({"from": "2026-01-01", "to": "2026-05-01"}, "month", local(2026, 1, 1), local(2026, 2, 1), 5),
        ({"from": "2006-12-31", "to": "2026-12-23"}, "month", local(2006, 12, 1), local(2007, 1, 1), 241),
    ],
)
async def test_the_steps_follow_the_length_of_the_timeframe(admin, asked, step, first, second, steps):
    usage = await _usage(admin, **{"timeframe": "custom"} | asked)

    assert (usage["step"], _starts(usage)[:2], len(usage["series"])) == (step, [first, second], steps)


async def test_steps_start_on_the_clock_and_the_first_and_last_are_cut_off(admin, engine):
    now = local(2026, 12, 23, 12, 2, 30)
    admin.app.state.clock.now = lambda: now
    await _add_request(engine, None, "refused", sent_at=now - timedelta(minutes=61))
    await _add_request(engine, None, "refused", sent_at=now - timedelta(minutes=60))

    usage = await _usage(admin, timeframe="hour")

    assert (_starts(usage)[0], _starts(usage)[-1]) == (local(2026, 12, 23, 11), local(2026, 12, 23, 12))
    assert _by_start(usage, "requests") == {local(2026, 12, 23, 11): 1}


async def test_each_step_has_the_numbers_of_its_own_requests_and_they_add_up_to_the_total(admin, engine):
    _, key = await _add_app(engine, "Pilot")
    midnight = local(2026, 12, 20)
    await _add_request(engine, key, "done", _attempt(1, 2, "0.1", "1"), sent_at=NOW - MONTH, took=100)
    await _add_request(engine, key, "failed", _attempt(10, 0, "0.2", "2"), sent_at=midnight - timedelta(microseconds=1))
    await _add_request(engine, key, "done", _attempt(100, 5, "0.3", "3"), sent_at=midnight, took=200)
    await _add_request(engine, key, "done", _attempt(200, 5, "0.4", "4"), sent_at=midnight + MINUTE, took=400)
    await _add_request(engine, None, "refused", sent_at=NOW)

    usage = await _usage(admin)

    days = [local(2026, 11, 23), local(2026, 12, 19), midnight, local(2026, 12, 23)]
    assert _by_start(usage, "requests") == dict(zip(days, (1, 1, 2, 1), strict=True))
    assert usage["series"][27] == {
        "starts_at": midnight.isoformat(),
        "requests": 2,
        "done": 2,
        "refused": 0,
        "failed": 0,
        "tokens_in": 300,
        "tokens_out": 10,
        "real_cost": "0.70",
        "demo_cost": "7.00",
        "median_ms": 300,
        "p95_ms": 390,
    }
    for name in ADD_UP:
        assert Decimal(usage["total"][name]) == sum(Decimal(step[name]) for step in usage["series"]), name


@pytest.mark.parametrize("timeframe", ["hour", "day", "3-days", "week", "month"])
async def test_a_request_at_the_very_last_moment_is_in_the_last_step(admin, engine, timeframe):
    await _add_request(engine, None, "refused")

    usage = await _usage(admin, timeframe=timeframe)

    assert usage["total"]["requests"] == usage["series"][-1]["requests"] == 1


async def test_a_day_when_the_clocks_change_is_one_step(admin, engine, berlin):
    # The clocks go forward in the night of 29 March, so that day has 23 hours.
    for sent_at in (local(2026, 3, 29), local(2026, 3, 29, 23, 59), local(2026, 3, 30), local(2026, 3, 30, 0, 30)):
        await _add_request(engine, None, "refused", sent_at=sent_at)

    usage = await _usage(admin, **{"timeframe": "custom", "from": "2026-03-27", "to": "2026-03-31"})

    assert _starts(usage) == [local(2026, 3, day) for day in range(27, 32)]
    assert _by_start(usage, "requests") == {local(2026, 3, 29): 2, local(2026, 3, 30): 2}


async def test_three_days_with_the_extra_hour_still_go_per_hour(admin, berlin):
    usage = await _usage(admin, **{"timeframe": "custom", "from": "2026-10-24", "to": "2026-10-26"})

    assert (usage["step"], len(usage["series"])) == ("hour", 73)


@pytest.mark.parametrize(
    ("first_day", "last_day", "step", "starts"),
    [
        ("2026-10-23", "2026-10-27", "day", [(10, day) for day in range(23, 28)]),
        # 120 days, and one more.
        (
            "2026-08-01",
            "2026-11-28",
            "day",
            [(month, day) for month, days in ((8, 31), (9, 30), (10, 31), (11, 28)) for day in range(1, days + 1)],
        ),
        ("2026-08-01", "2026-11-29", "month", [(8, 1), (9, 1), (10, 1), (11, 1)]),
    ],
)
async def test_days_and_months_when_the_clocks_go_back_are_one_step_each(
    admin, berlin, first_day, last_day, step, starts
):
    # The clocks go back in the night of 25 October, so that day has 25 hours.
    usage = await _usage(admin, **{"timeframe": "custom", "from": first_day, "to": last_day})

    assert (usage["step"], _starts(usage)) == (step, [local(2026, month, day) for month, day in starts])


async def test_a_request_tried_on_two_models_counts_at_both_and_once_in_the_total(admin, engine):
    app_id, key = await _add_app(engine, "Pilot")
    luna = {"model": "gpt-6-luna"}
    haiku = {"model": "claude-haiku-5-5", "provider": "anthropic"}
    failed_try = _attempt(10, 1, "0.5", "5", failed=True, **luna)
    await _add_request(engine, key, "done", failed_try, _attempt(20, 2, "2", "3", **haiku), took=900)
    # Two tries at one model are one request there.
    failed_try = _attempt(30, 3, "0.1", "1", failed=True, **luna)
    await _add_request(engine, key, "done", failed_try, _attempt(40, 4, "0.1", "1", **luna), took=100)
    # Not answered, so its time isn't a reply time.
    await _add_request(engine, key, "failed", _attempt(50, 0, "0.1", "1", failed=True, **luna), took=5000)
    # It failed before any model answered.
    await _add_request(engine, key, "failed", _unknown_try(is_failed=True))

    usage = await _usage(admin, app_id)

    assert usage["models"] == [
        {
            "provider": "anthropic",
            "model": "claude-haiku-5-5",
            "requests": 1,
            "tokens_in": 20,
            "tokens_out": 2,
            "real_cost": "2.00",
            "demo_cost": "3.00",
            "median_ms": 900,
        },
        {
            "provider": "openai",
            "model": "gpt-6-luna",
            "requests": 3,
            "tokens_in": 130,
            "tokens_out": 8,
            "real_cost": "0.80",
            "demo_cost": "8.00",
            "median_ms": 100,  # only of the request it answered itself
        },
    ]
    assert {name: usage["total"][name] for name in ("requests", "tokens_in", "real_cost")} == {
        "requests": 4,
        "tokens_in": 150,
        "real_cost": "2.80",
    }


async def test_a_model_that_only_failed_has_no_reply_time_when_another_one_answered(admin, engine):
    failed_try = _attempt(1, 0, "2", model="broken", failed=True)
    await _add_request(engine, None, "done", failed_try, _attempt(1, 1, "1", model="good"), took=9000)

    models = (await _usage(admin))["models"]

    assert [(model["model"], model["median_ms"]) for model in models] == [("broken", None), ("good", 9000)]


async def test_a_model_without_an_answered_request_has_no_reply_time(admin, engine):
    await _add_request(engine, None, "failed", _attempt(1, 0, "0.1", model="gpt-6-luna", failed=True), took=100)

    [model] = (await _usage(admin))["models"]

    assert (model["requests"], model["median_ms"]) == (1, None)


async def test_with_demo_prices_the_models_go_by_their_demo_cost(engine, key_secret):
    async with running_gateway(make_settings(price_list="demo")) as running:
        await sign_up(running)
        now = running.app.state.clock.now()
        await _add_request(engine, None, "done", _attempt(1, 1, "2", "1", model="a"), sent_at=now)
        await _add_request(engine, None, "done", _attempt(1, 1, "1", "2", model="b"), sent_at=now)

        usage = await _usage(running)

    assert [model["model"] for model in usage["models"]] == ["b", "a"]


async def test_reasons_are_the_most_frequent_first_and_only_of_refused_and_failed(admin, engine):
    await _add_request(engine, None, "done", reason="not a reason")
    await _add_request(engine, None, "refused", reason="invalid key")
    for _ in range(2):
        await _add_request(engine, None, "failed", reason="provider failed")

    assert (await _usage(admin))["reasons"] == [
        {"status": "failed", "reason": "provider failed", "requests": 2},
        {"status": "refused", "reason": "invalid key", "requests": 1},
    ]


async def test_after_ten_reasons_the_rest_is_one_row(admin, engine):
    for reason in "abcdefghij":
        for _ in range(2):
            await _add_request(engine, None, "refused", reason=reason)
    assert len((await _usage(admin))["reasons"]) == 10  # nothing is left for a row of the rest

    for reason in "klm":
        await _add_request(engine, None, "failed", reason=reason)
    reasons = (await _usage(admin))["reasons"]

    assert [row["reason"] for row in reasons] == [*"abcdefghij", None]
    assert reasons[-1] == {"status": None, "reason": None, "requests": 3}


@pytest.mark.parametrize("deleted", [False, True])
async def test_an_apps_own_address_agrees_with_its_row_and_leaves_the_others_out(admin, engine, deleted):
    app_id, key = await _add_app(engine, "Pilot", deleted=deleted)
    old_key = await add_unusable_key(engine, app_id, cancelled=True)
    _, other_key = await _add_app(engine, "Other")
    await _add_request(engine, key, "done", _attempt(1, 2, "0.1", "3", model="mine"), took=100)
    await _add_request(engine, old_key, "refused", reason="key cancelled")
    await _add_request(engine, other_key, "done", _attempt(10, 20, "9", "9", model="other"), took=900)
    await _add_request(engine, None, "refused", reason="invalid key")

    usage = await _usage(admin, app_id)

    [row] = [row for row in (await _usage(admin))["apps"] if row["app"] and row["app"]["id"] == app_id]
    assert usage["total"] == {name: row[name] for name in NOTHING}
    assert (usage["total"]["requests"], usage["series"][-1]["requests"]) == (2, 2)
    assert [model["model"] for model in usage["models"]] == ["mine"]
    assert usage["reasons"] == [{"status": "refused", "reason": "key cancelled", "requests": 1}]
    assert "apps" not in usage


async def test_an_app_that_does_not_exist_is_not_found(admin):
    assert refusal_of(await admin.get("/api/apps/99/usage")) == (404, "not_found", "There is no such app")


async def test_both_addresses_take_a_timeframe_and_refuse_a_wrong_one(admin, engine):
    app_id, key = await _add_app(engine, "Pilot")
    await _add_request(engine, key, "refused", sent_at=local(2026, 12, 10, 23, 59))
    await _add_request(engine, key, "refused", sent_at=local(2026, 12, 11))
    the_10th = {"timeframe": "custom", "from": "2026-12-10", "to": "2026-12-10"}

    for address in ("/api/usage", f"/api/apps/{app_id}/usage"):
        assert (await admin.get(address, params=the_10th)).json()["total"]["requests"] == 1
        assert refusal_of(await admin.get(address, params={"timeframe": "year"}))[:2] == (400, "bad_request")


async def test_a_request_that_arrives_while_adding_up_is_in_no_part_of_the_answer(admin, engine, monkeypatch):
    _, key = await _add_app(engine, "Pilot")
    add_up_models = usage_service._models

    async def one_arrives_first(*asked):
        await _add_request(engine, key, "refused", _attempt(1, 1, "1", model="late"), reason="late")
        return await add_up_models(*asked)

    monkeypatch.setattr(usage_service, "_models", one_arrives_first)

    usage = await _usage(admin)

    assert (usage["total"], usage["models"], usage["reasons"]) == (NOTHING, [], [])


async def _two_providers(engine):
    """Requests at both providers: of a live app, a deleted one and a made-up key."""
    pilot_id, pilot = await _add_app(engine, "Pilot")
    _, old = await _add_app(engine, "Old pilot", deleted=True)
    luna = {"model": "gpt-6-luna"}
    haiku = {"model": "claude-haiku-5-5", "provider": "anthropic"}
    await _add_request(engine, pilot, "done", _attempt(100, 10, "1", "10", **luna), took=100)
    # Tried at OpenAI first, and answered by Anthropic.
    lost = _attempt(20, 2, "0.2", "2", failed=True, **luna)
    await _add_request(engine, pilot, "done", lost, _attempt(30, 3, "0.3", "3", **haiku), took=300)
    await _add_request(engine, old, "done", _attempt(40, 4, "0.4", "4", **haiku), took=500)
    await _add_request(engine, pilot, "failed", _attempt(50, 0, "0.5", "5", failed=True, **haiku), reason="broke")
    await _add_request(engine, pilot, "refused", reason="no budget")
    await _add_request(engine, None, "refused", reason="invalid key")
    return pilot_id


def _sums(numbers):
    names = ("requests", "done", "refused", "failed", "tokens_in", "tokens_out", "real_cost", "demo_cost", "median_ms")
    return tuple(numbers.get(name) for name in names)


async def test_with_a_provider_only_its_requests_and_their_tries_there_are_added_up(admin, engine):
    pilot_id = await _two_providers(engine)

    usage = await _usage(admin, provider="openai")

    openai = (2, 2, 0, 0, 120, 12, "1.20", "12.00", 200)
    assert _sums(usage["total"]) == _sums(usage["series"][-1]) == openai
    assert _names(usage) == ["Pilot"]
    assert _sums(usage["apps"][0]) == openai
    assert [(model["provider"], model["requests"], model["real_cost"]) for model in usage["models"]] == [
        ("openai", 2, "1.20")
    ]
    assert usage["reasons"] == []
    assert _sums((await _usage(admin, pilot_id, provider="openai"))["total"]) == openai

    usage = await _usage(admin, provider="anthropic")

    assert _sums(usage["total"]) == (3, 2, 0, 1, 120, 7, "1.20", "12.00", 400)
    assert _names(usage) == ["Pilot", "Old pilot"]
    assert _sums(usage["apps"][0]) == (2, 1, 0, 1, 80, 3, "0.80", "8.00", 300)
    assert _sums(usage["apps"][1]) == (1, 1, 0, 0, 40, 4, "0.40", "4.00", 500)
    assert [model["provider"] for model in usage["models"]] == ["anthropic"]
    assert usage["reasons"] == [{"status": "failed", "reason": "broke", "requests": 1}]
    assert _sums((await _usage(admin, pilot_id, provider="anthropic"))["total"]) == _sums(usage["apps"][0])


async def test_the_providers_together_are_everything_but_what_was_refused_before_any_of_them(admin, engine):
    await _two_providers(engine)

    everything = (await _usage(admin))["total"]
    each = [(await _usage(admin, provider=name))["total"] for name in ("openai", "anthropic", "northwind")]

    for name in ("tokens_in", "tokens_out", "real_cost", "demo_cost"):
        assert sum(Decimal(total[name]) for total in each) == Decimal(everything[name]), name
    # The request tried at both is one of each.
    assert sum(total["requests"] for total in each) == everything["requests"] - everything["refused"] + 1
    assert each[2] == NOTHING


async def test_a_provider_takes_no_more_queries(admin, engine):
    async def of_openai(browser):
        return await _usage(browser, provider="openai")

    await _two_providers(engine)

    assert len(await queries_of(admin, of_openai)) == len(await queries_of(admin, _usage))


async def test_a_name_that_is_no_provider_is_refused(admin, engine):
    app_id, _ = await _add_app(engine, "Pilot")

    for address in ("/api/usage", f"/api/apps/{app_id}/usage"):
        assert refusal_of(await admin.get(address, params={"provider": "mistral"}))[:2] == (400, "bad_request")


async def _answered(engine, key_id, sent_at, tokens, real):
    await _add_request(engine, key_id, "done", _attempt(tokens, 0, real), sent_at=sent_at, took=tokens)


@pytest.mark.parametrize("app_page", [False, True])
async def test_before_is_the_period_just_as_long_right_before(admin, engine, app_page):
    app_id, key_id = await _add_app(engine, "Pilot")
    await _answered(engine, key_id, NOW, 100, "0.01")
    await _answered(engine, key_id, NOW - MONTH, 500, "0.05")  # the first moment of the timeframe itself
    await _answered(engine, key_id, NOW - MONTH - MINUTE, 200, "0.02")
    await _answered(engine, key_id, NOW - 2 * MONTH, 300, "0.03")  # the period's first moment
    await _answered(engine, key_id, NOW - 2 * MONTH - MINUTE, 400, "0.04")  # older than the period

    usage = await _usage(admin, app_id if app_page else None)

    assert usage["total"]["requests"] == 2
    before = usage["before"]
    assert (before["requests"], before["tokens_in"], before["real_cost"], before["p95_ms"]) == (2, 500, "0.05", 295)


async def test_before_is_none_without_a_request_in_it(admin, engine):
    _, key_id = await _add_app(engine, "Pilot")
    await _answered(engine, key_id, NOW, 100, "0.01")

    assert (await _usage(admin))["before"] is None


async def test_before_keeps_to_the_picked_provider(admin, engine):
    _, key_id = await _add_app(engine, "Pilot")
    last_month = NOW - MONTH - MINUTE
    openai, northwind = _attempt(10, 0, "0.01"), _attempt(20, 0, "0.02", provider="northwind", failed=True)
    await _add_request(engine, key_id, "done", northwind, openai, sent_at=last_month)
    await _add_request(engine, key_id, "done", _attempt(40, 0, "0.04", provider="northwind"), sent_at=last_month)

    before = (await _usage(admin, provider="openai"))["before"]

    assert (before["requests"], before["tokens_in"], before["real_cost"]) == (1, 10, "0.01")


async def _csv(browser, **asked):
    """The downloaded file, and its lines as cells."""
    answer = await browser.get("/api/usage.csv", params=asked)
    assert answer.status_code == 200, answer.text
    return answer, list(csv.reader(io.StringIO(answer.content.decode("utf-8-sig"))))


async def test_the_csv_has_the_rows_of_the_table_with_the_same_numbers(admin, engine):
    _, pilot = await _add_app(engine, "Pilot")
    _, gone = await _add_app(engine, "Gone, long ago", deleted=True)
    await _add_request(engine, pilot, "done", _attempt(10, 20, "0.000001"), took=1500)
    await _add_request(engine, gone, "failed", _attempt(1, 2, "0.5", failed=True))
    await _add_request(engine, None, "refused")

    answer, (heads, *lines) = await _csv(admin)

    assert heads == ["App", "Requests", "Tokens in", "Tokens out", "Cost", "Median reply (ms)", "Last request"]
    at = "2026-12-23 12:00:00"
    assert lines == [
        ["Gone, long ago (deleted)", "1", "1", "2", "0.50", "", at],
        ["Pilot", "1", "10", "20", "0.000001", "1500", at],
        ["No app", "1", "0", "0", "0.00", "", at],
    ]
    assert answer.headers["content-type"] == "text/csv; charset=utf-8"
    assert answer.headers["content-disposition"] == 'attachment; filename="usage-2026-11-23-to-2026-12-23.csv"'


async def test_the_csv_has_all_apps_and_not_only_the_first_12(admin, engine):
    for number in range(15):
        _, key_id = await _add_app(engine, f"App {number}")
        await _add_request(engine, key_id)

    _, lines = await _csv(admin)

    assert len(lines) == 16


@pytest.mark.parametrize("name", ["=1+1", "+1", "-1", "@SUM(A1)"])
async def test_a_name_that_a_spreadsheet_would_run_is_written_as_text(admin, engine, name):
    _, key_id = await _add_app(engine, name)
    await _add_request(engine, key_id)

    _, (_, line) = await _csv(admin)

    assert line[0] == "'" + name


async def test_the_csv_keeps_to_the_timeframe_and_the_provider(admin, engine):
    _, pilot = await _add_app(engine, "Pilot")
    _, other = await _add_app(engine, "Other")
    await _add_request(engine, pilot, "done", _attempt(10, 0, "0.01", provider="northwind"))
    await _add_request(engine, other, "done", _attempt(20, 0, "0.02"))
    await _add_request(engine, pilot, "done", _attempt(40, 0, "0.04", provider="northwind"), sent_at=NOW - MONTH)

    answer, (_, *lines) = await _csv(admin, timeframe="week", provider="northwind")

    assert [line[:3] for line in lines] == [["Pilot", "1", "10"]]
    assert answer.headers["content-disposition"].endswith('usage-2026-12-16-to-2026-12-23-northwind.csv"')


async def test_the_csv_is_for_viewers_too_and_needs_a_login(admin, engine):
    async with viewer_of(admin, engine) as viewer:
        assert (await viewer.get("/api/usage.csv")).status_code == 200
    admin.cookies.clear()
    assert (await admin.get("/api/usage.csv")).status_code == 401
