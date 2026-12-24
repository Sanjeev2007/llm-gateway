"""The Usage page (a small part of tasks 83 and 85): the last 7 days of the request log, added up."""
from datetime import datetime, timedelta
from decimal import Decimal
from uuid import uuid4

import pytest
from sqlalchemy import event

from app.core.db import create_session_factory
from app.models import App, GatewayKey, Request, RequestAttempt
from tests.helpers import (
    another_browser,
    make_settings,
    refusal_of,
    running_gateway,
    save_provider,
    send,
    sign_up,
    viewer_of,
)

NOW = datetime(2026, 12, 23, 12, 0).astimezone()
WEEK = timedelta(days=7)
NOTHING = {
    "requests": 0,
    "done": 0,
    "refused": 0,
    "failed": 0,
    "tokens_in": 0,
    "tokens_out": 0,
    "real_cost": "0.00",
    "demo_cost": "0.00",
}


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


async def _add_key(engine, app_id, *, cancelled=False):
    return await _save(engine, GatewayKey(encrypted_key="locked", app_id=app_id, is_cancelled=cancelled))


async def _add_app(engine, name, *, deleted=False):
    """An app with one key. Gives both ids."""
    app_id = await _save(engine, App(name=name, is_deleted=deleted))
    return app_id, await _add_key(engine, app_id, cancelled=deleted)


def _attempt(tokens_in, tokens_out, real, demo=None):
    costs = {"real_cost": Decimal(real), "demo_cost": demo and Decimal(demo)}
    return RequestAttempt(created_at=NOW, input_tokens=tokens_in, output_tokens=tokens_out, **costs)


async def _add_request(engine, key_id, status="done", *attempts, sent_at=NOW):
    """A request with these attempts, all at OpenAI."""
    async with create_session_factory(engine)() as session, session.begin():
        provider_id = await save_provider(session, "openai")
        request = Request(
            request_code=str(uuid4()), gateway_key_id=key_id, status=status, prompt="Hi", created_at=sent_at
        )
        session.add(request)
        await session.flush()
        for attempt in attempts:
            attempt.request_id, attempt.ai_provider_id = request.id, provider_id
            session.add(attempt)


async def _usage(browser):
    answer = await browser.get("/api/usage")
    assert answer.status_code == 200, answer.text
    return answer.json()


def _names(usage):
    return [row["app"] and row["app"]["name"] for row in usage["apps"]]


async def test_no_requests_give_zeros_and_no_rows(admin, engine):
    await _add_app(engine, "Pilot")

    assert await _usage(admin) == {"price_list": "real", "total": NOTHING, "apps": []}


async def test_an_apps_row_is_its_requests_added_up(admin, engine):
    app_id, key = await _add_app(engine, "Pilot")
    failed_try = RequestAttempt(created_at=NOW, is_failed=True)  # nothing known about its tokens or cost
    # Two attempts with the same numbers, which mustn't be taken for one.
    await _add_request(engine, key, "done", _attempt(100, 20, "0.25", "10"), _attempt(100, 20, "0.25", "10"))
    await _add_request(engine, key, "done", failed_try, _attempt(7, 3, "0.10", "4"), sent_at=NOW - timedelta(days=2))
    await _add_request(engine, key, "failed", _attempt(50, 0, "0.05", "2"))
    await _add_request(engine, key, "refused")
    await _add_request(engine, key, "refused")
    await _add_request(engine, key, "started", RequestAttempt(created_at=NOW))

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
    }


async def test_a_request_from_exactly_7_days_ago_counts_and_an_older_one_does_not(admin, engine):
    _, key = await _add_app(engine, "Pilot")
    _, old_key = await _add_app(engine, "Only older ones")
    just_outside = NOW - WEEK - timedelta(microseconds=1)
    await _add_request(engine, key, "done", _attempt(1, 1, "1"), sent_at=NOW - WEEK)
    await _add_request(engine, key, "done", _attempt(10, 10, "10"), sent_at=just_outside)
    await _add_request(engine, old_key, "done", _attempt(10, 10, "10"), sent_at=just_outside)

    usage = await _usage(admin)

    assert _names(usage) == ["Pilot"]
    assert (usage["total"]["requests"], usage["total"]["tokens_in"], usage["total"]["real_cost"]) == (1, 1, "1.00")
    assert datetime.fromisoformat(usage["apps"][0]["last_request"]) == NOW - WEEK


async def test_a_cancelled_key_counts_for_its_app(admin, engine):
    app_id, key = await _add_app(engine, "Pilot")
    old_key = await _add_key(engine, app_id, cancelled=True)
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
    for name, total in usage["total"].items():
        assert Decimal(total) == sum(Decimal(row[name]) for row in usage["apps"]), name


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
    _, key = await _add_app(engine, "Pilot")
    await _add_request(engine, key, "done", _attempt(1, 1, "1"))

    async with viewer_of(admin, engine) as viewer:
        assert await _usage(viewer) == await _usage(admin)
    async with another_browser(admin) as stranger:
        assert refusal_of(await stranger.get("/api/usage"))[:2] == (401, "not_logged_in")
        await sign_up(stranger, "Lea", "lea@example.com")
        assert refusal_of(await stranger.get("/api/usage"))[:2] == (403, "waiting")


async def test_more_apps_take_no_more_queries(admin, engine):
    async def queries_to_open():
        seen = []

        def keep(_conn, _cursor, statement, *_):
            seen.append(statement)

        database = admin.app.state.engine.sync_engine
        event.listen(database, "before_cursor_execute", keep)
        await _usage(admin)
        event.remove(database, "before_cursor_execute", keep)
        return len(seen)

    for_none = await queries_to_open()
    for name in ("One", "Two", "Three"):
        _, key = await _add_app(engine, name)
        await _add_request(engine, key, "done", _attempt(1, 1, "1"))

    assert await queries_to_open() == for_none
