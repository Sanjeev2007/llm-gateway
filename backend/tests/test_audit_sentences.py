"""The audit of apps, keys, developers, budgets and providers: each action's kind and sentence."""
from datetime import datetime

import pytest
from sqlalchemy import text

from app.core.db import create_session_factory
from app.models import provider_id
from app.services.audit import add_audit_record
from tests.helpers import running_gateway, sign_up

# A day below 10, to see that no 0 is put in front of it. On the gateway's own clock.
MADE_AT = datetime(2026, 12, 3, 14, 5).astimezone()
ABOUT_APP = {"app_id": 1}
ABOUT_KEY = {"app_id": 1, "gateway_key_id": 1}
ABOUT_DEVELOPER = {"developer_id": 1}
ABOUT_BUDGET = {"app_id": 1, "ai_provider_id": provider_id("openai")}


@pytest.fixture
async def client(engine):
    """An admin is logged in. There's one app, "Survey chat", with one key, and one developer: all have the id 1."""
    async with running_gateway() as running:  # fills the providers
        await sign_up(running)
        async with engine.begin() as conn:
            await conn.execute(text("INSERT INTO apps (name) VALUES ('Survey chat')"))
            await conn.execute(
                text("INSERT INTO gateway_keys (encrypted_key, app_id, created_at) VALUES ('locked', 1, :made)"),
                {"made": MADE_AT},
            )
            await conn.execute(text("INSERT INTO developers (name, email) VALUES ('Ravi', 'ravi@example.com')"))
        yield running


async def add(engine, action, done_by_id=1, when=MADE_AT, **filled):
    async with create_session_factory(engine)() as session, session.begin():
        add_audit_record(session, done_by_id=done_by_id, action=action, when=when, **filled)


async def audit(client):
    """The records, over a timeframe that always holds the dates used here."""
    params = {"timeframe": "custom", "from": "2026-12-01", "to": "2026-12-31"}
    return (await client.get("/api/audit", params=params)).json()


async def newest(client):
    return (await audit(client))["records"][0]


SENTENCES = [
    ("app_added", ABOUT_APP, "App", "Added Survey chat"),
    ("app_renamed", ABOUT_APP, "App", "Renamed Survey chat"),
    ("app_deleted", ABOUT_APP, "App", "Deleted Survey chat"),
    ("key_created", ABOUT_KEY, "Key", "Key created for Survey chat"),
    ("key_cancelled", ABOUT_KEY, "Key", "Survey chat's key cancelled"),
    ("developer_added", ABOUT_APP | ABOUT_DEVELOPER, "Developer", "Added Ravi (ravi@example.com) to Survey chat"),
    (
        "developer_removed", ABOUT_APP | ABOUT_DEVELOPER, "Developer",
        "Removed Ravi (ravi@example.com) from Survey chat",
    ),
    ("developer_name_changed", ABOUT_DEVELOPER, "Developer", "Ravi's name"),
    ("developer_email_changed", ABOUT_DEVELOPER, "Developer", "Ravi's email"),
    ("monthly_amount_changed", ABOUT_BUDGET, "Budget", "Survey chat: OpenAI monthly amount"),
    ("alert_level_changed", ABOUT_BUDGET, "Budget", "Survey chat: OpenAI alert level"),
    ("provider_marked_down", {"ai_provider_id": provider_id("anthropic")}, "Outage switch", "Anthropic marked down"),
    ("provider_marked_up", {"ai_provider_id": provider_id("anthropic")}, "Outage switch", "Anthropic marked up"),
    ("fake_mode_changed", {"ai_provider_id": provider_id("northwind")}, "Fake provider", "Northwind AI mode"),
]


@pytest.mark.parametrize("action, filled, kind, sentence", SENTENCES)
async def test_each_action_has_its_kind_and_sentence(client, engine, action, filled, kind, sentence):
    await add(engine, action, **filled)
    record = await newest(client)
    assert (record["kind"], record["what"]) == (kind, sentence)


async def test_a_key_look_says_when_the_key_was_made(client, engine):
    await add(engine, "key_created", **ABOUT_KEY)
    await add(engine, "key_looked_at", when=datetime(2026, 12, 23, 9, 0).astimezone(), **ABOUT_KEY)
    body = await audit(client)
    assert body["total"] == 2
    assert [record["what"] for record in body["records"]] == [
        "Survey chat's key looked at (made 3 Dec 2026, 14:05)",
        "Key created for Survey chat",
    ]
    assert body["records"][0]["kind"] == "Key looked at"


async def test_a_renamed_app_shows_its_new_name_on_old_records(client, engine):
    await add(engine, "app_added", **ABOUT_APP)
    async with engine.begin() as conn:
        await conn.execute(text("UPDATE apps SET name = 'Poll chat'"))
    assert (await newest(client))["what"] == "Added Poll chat"


async def test_a_changed_developer_shows_as_now_on_old_records(client, engine):
    await add(engine, "developer_added", **ABOUT_APP | ABOUT_DEVELOPER)
    async with engine.begin() as conn:
        await conn.execute(text("UPDATE developers SET name = 'Ravi K', email = 'rk@example.com'"))
    assert (await newest(client))["what"] == "Added Ravi K (rk@example.com) to Survey chat"


async def test_a_found_down_record_has_nobody_who_did_it(client, engine):
    await add(engine, "provider_found_down", done_by_id=None, ai_provider_id=provider_id("openai"))
    record = await newest(client)
    assert (record["who"], record["kind"], record["what"]) == (None, "Outage switch", "OpenAI found down")


async def test_braces_in_names_are_shown_as_typed(client, engine):
    async with engine.begin() as conn:
        await conn.execute(text("UPDATE apps SET name = 'Chat {made} {0}'"))
        await conn.execute(text("UPDATE developers SET name = '{app}', email = '{x}@example.com'"))
    await add(engine, "developer_added", **ABOUT_APP | ABOUT_DEVELOPER)
    assert (await newest(client))["what"] == "Added {app} ({x}@example.com) to Chat {made} {0}"
