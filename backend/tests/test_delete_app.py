"""Task 51: an admin deletes an app, for good."""
import asyncio
from datetime import timedelta
from decimal import Decimal

import pytest
from sqlalchemy import select, text

from app.core.clock import Clock
from app.core.db import create_session_factory
from app.models import Budget
from app.services import apps
from app.services.providers.base import Provider, ProviderChunk
from app.services.top_ups import bring_budget_up_to_date
from tests.helpers import (
    AUDIT,
    at_once,
    budget_money,
    make_settings,
    query_rows,
    refusal_of,
    running_gateway,
    send,
    sign_up,
    viewer_of,
)

SAM = {"name": "Sam", "email": "sam@example.com"}
LEA = {"name": "Lea", "email": "lea@example.com"}


@pytest.fixture
async def admin(engine, app_key):
    """Raj's browser. He's the admin. Sam is on "Survey chat" (1), which has a key. Nobody is on "Rocket" (2)."""
    async with running_gateway() as running:
        await sign_up(running)
        async with engine.begin() as conn:
            await conn.execute(text("INSERT INTO apps (name) VALUES ('Rocket')"))
        await running.post("/api/apps/1/developers", json=SAM)
        yield running


async def _delete(browser, app_id=1):
    return await browser.post(f"/api/apps/{app_id}/delete")


async def _records(engine):
    """What happened after the fixture added Sam."""
    return await query_rows(
        engine, f"SELECT done_by, action, app_id, gateway_key_id FROM {AUDIT} WHERE id > 1 ORDER BY id"
    )


async def _state(engine):
    """The apps with their names, the keys, developers, links, budget amounts and new records."""
    return [
        await query_rows(engine, "SELECT id, name, is_deleted FROM apps ORDER BY id"),
        await query_rows(engine, "SELECT id, is_cancelled FROM gateway_keys ORDER BY id"),
        await query_rows(engine, "SELECT name FROM developers ORDER BY id"),
        await query_rows(engine, "SELECT app_id, developer_id FROM app_developers ORDER BY 1, 2"),
        await query_rows(
            engine,
            "SELECT p.name, monthly_amount, alert_below_amount FROM budgets b"
            " JOIN ai_providers p ON p.id = ai_provider_id ORDER BY b.id",
        ),
        await _records(engine),
    ]


NOTHING_CHANGED = [
    [(1, "Survey chat", False), (2, "Rocket", False)],
    [(1, False)],
    [("Sam",)],
    [(1, 1)],
    [("northwind", 50, 10)],
    [],
]


# --- What deleting does ---


async def test_the_app_is_marked_deleted_without_a_key_or_developers(admin, engine):
    answer = await _delete(admin)
    assert (answer.status_code, answer.content) == (204, b"")
    assert await _state(engine) == [
        [(1, "Survey chat", True), (2, "Rocket", False)],
        [(1, True)],  # no new key
        [("Sam",)],  # still a developer, on no app
        [],
        [("northwind", 50, 10)],
        [("Raj", "app_deleted", 1, None), ("Raj", "key_cancelled", 1, 1)],
    ]
    # Who was on it is still in the audit.
    assert await query_rows(engine, f"SELECT developer, email FROM {AUDIT} WHERE id = 1") == [
        ("Sam", "sam@example.com")
    ]


async def test_an_app_without_a_working_key_has_no_key_record(admin, engine):
    await _delete(admin, app_id=2)
    assert await _records(engine) == [("Raj", "app_deleted", 2, None)]


async def test_a_developer_who_is_also_on_another_app_stays_there(admin, engine):
    await admin.post("/api/apps/1/developers", json=LEA)
    await admin.post("/api/apps/2/developers", json=SAM)
    await _delete(admin)
    assert await query_rows(engine, "SELECT name FROM developers ORDER BY id") == [("Sam",), ("Lea",)]
    assert await query_rows(engine, "SELECT app_id, developer_id FROM app_developers") == [(2, 1)]


async def test_its_names_stay_taken(admin):
    await admin.post("/api/apps/1/rename", json={"name": "Comet"})
    await _delete(admin)
    budgets = [
        {"provider": provider, "monthly_amount": "1", "alert_amount": None}
        for provider in ("openai", "anthropic", "northwind")
    ]
    for name in ("comet", "Survey-chat"):  # its last name, and an old one
        answer = await admin.post("/api/apps", json={"name": name, "developers": [LEA], "budgets": budgets})
        assert refusal_of(answer) == (409, "already_taken", "app name already taken")


# --- Its requests ---


async def test_the_next_request_is_refused_with_app_deleted_and_saved(admin, engine, app_key):
    await send(admin, app_key)
    await _delete(admin)
    assert refusal_of(await send(admin, app_key)) == (401, "app_deleted", "app deleted")
    # The old request still shows the app's name, and that it's deleted.
    assert await query_rows(
        engine,
        "SELECT r.status, r.status_reason, r.gateway_key_id, a.name, a.is_deleted FROM requests r"
        " JOIN gateway_keys k ON k.id = r.gateway_key_id JOIN apps a ON a.id = k.app_id ORDER BY r.created_at",
    ) == [("done", None, 1, "Survey chat", True), ("refused", "app deleted", 1, "Survey chat", True)]


async def test_a_request_that_is_running_finishes_and_is_charged(engine, app_key):
    started, finish = asyncio.Event(), asyncio.Event()

    class SlowProvider(Provider):
        async def stream_chat(self, model, messages, max_tokens=500):
            started.set()
            await finish.wait()
            yield ProviderChunk(text="Hello", tokens_in=100, tokens_out=100)

    async with running_gateway(providers={"northwind": SlowProvider()}) as admin:
        await sign_up(admin)
        request = asyncio.create_task(send(admin, app_key))
        await asyncio.wait_for(started.wait(), timeout=5)
        assert (await _delete(admin)).status_code == 204
        finish.set()
        assert (await request).status_code == 200
        assert refusal_of(await send(admin, app_key)) == (401, "app_deleted", "app deleted")
    # 100 tokens in at $0.10 and 100 out at $0.40 per million.
    assert await budget_money(engine, "northwind") == (Decimal("0.00005"), 0)


# --- Its budgets ---


async def test_nothing_is_added_at_its_next_top_up_date(admin, engine):
    await _delete(admin)
    after_the_top_up = Clock().today() + timedelta(days=40)
    months = await query_rows(engine, "SELECT * FROM budget_months")
    assert len(months) == 1

    async with running_gateway(make_settings(test_today=after_the_top_up)):  # starting brings budgets up to date
        assert await query_rows(engine, "SELECT * FROM budget_months") == months

    async with create_session_factory(engine)() as session, session.begin():
        budget = await session.scalar(select(Budget).with_for_update())
        await bring_budget_up_to_date(session, budget, after_the_top_up)
    assert await query_rows(engine, "SELECT * FROM budget_months") == months


# --- Refusals ---


@pytest.mark.parametrize(
    ("address", "body"),
    [
        ("delete", None),
        ("rename", {"name": "Comet"}),
        ("developers", LEA),
        ("developers/1/remove", {"key_id": 1}),
        ("key/create", None),
        ("key/show", None),
        ("key/cancel", {"key_id": 1}),
        ("budgets", {"budgets": [{"provider": "openai", "monthly_amount": "5", "alert_amount": None}]}),
    ],
)
async def test_a_deleted_app_cannot_be_changed(admin, engine, address, body):
    await _delete(admin)
    before = await _state(engine)
    answer = await admin.post(f"/api/apps/1/{address}", json=body)
    assert refusal_of(answer) == (409, "out_of_date", "This app was deleted")
    assert await _state(engine) == before


async def test_an_unknown_app_is_not_found(admin):
    assert refusal_of(await _delete(admin, app_id=9)) == (404, "not_found", "There is no such app")


async def test_a_viewer_is_refused(admin, engine):
    async with viewer_of(admin, engine) as viewer:
        answer = await _delete(viewer)
    assert refusal_of(answer) == (403, "not_allowed", "Only admins can do this")
    assert await _state(engine) == NOTHING_CHANGED


async def test_a_forced_error_saves_nothing(admin, engine, monkeypatch):
    cancel_working_key = apps.cancel_working_key

    async def save_then_fail(session, *args):
        await cancel_working_key(session, *args)
        await session.flush()  # everything is in the database when it fails
        raise RuntimeError("forced")

    monkeypatch.setattr(apps, "cancel_working_key", save_then_fail)
    with pytest.raises(RuntimeError, match="forced"):
        await _delete(admin)
    assert await _state(engine) == NOTHING_CHANGED


async def test_of_two_admins_deleting_at_once_the_second_is_told(admin, engine):
    answers = await at_once(engine, "SELECT 1 FROM apps FOR UPDATE", _delete(admin), _delete(admin))
    deleted, refused = sorted(answers, key=lambda answer: answer.status_code)
    assert deleted.status_code == 204
    assert refusal_of(refused) == (409, "out_of_date", "This app was deleted")
    assert len(await _records(engine)) == 2
