"""Tasks 60 and 61: the fake provider's mode and the outage switch, admins only and in the audit."""
import asyncio
from contextlib import asynccontextmanager
from datetime import UTC, datetime

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from app.services.providers.northwind import MODES, mode_words
from tests.helpers import at_once, audit_saves_slowly, running_gateway, set_person, sign_up, wait_for_blocked

PICK_WORDS = (
    "Normal",
    "Slow",
    "Never starts",
    "Stops halfway",
    "Error",
    "Too many requests",
    "Out of money",
    "Written wrong",
)


@pytest.fixture
async def client(engine):
    """A gateway with Raj, the admin, logged in."""
    async with running_gateway() as running:
        await sign_up(running)
        yield running


async def _become_viewer(client, engine):
    client.cookies.clear()
    await sign_up(client, "Mia", "mia@example.com")
    await set_person(engine, "Mia", "status", "approved")


async def _records(engine) -> list[tuple]:
    query = 'SELECT who, what, company, "from", "to", "when" IS NOT NULL FROM audit_records ORDER BY id'
    async with engine.connect() as conn:
        return [tuple(row) for row in await conn.execute(text(query))]


@asynccontextmanager
async def _audit_refuses_records(engine):
    async with engine.begin() as conn:
        await conn.execute(text("ALTER TABLE audit_records ADD CONSTRAINT no_more CHECK (false) NOT VALID"))
    try:
        yield
    finally:
        async with engine.begin() as conn:
            await conn.execute(text("ALTER TABLE audit_records DROP CONSTRAINT no_more"))


def _set_mode(client, mode):
    return client.put("/api/providers/northwind/mode", json={"mode": mode})


def _fake_mode(client) -> str:
    return client.app.state.providers["northwind"].mode


def test_each_mode_is_recorded_in_the_words_of_the_pick():
    assert tuple(mode_words(mode) for mode in MODES) == PICK_WORDS


async def test_a_changed_mode_is_in_the_audit_with_the_old_and_new_one(client, engine):
    await _set_mode(client, "never_starts")
    await _set_mode(client, "out_of_money")
    assert await _records(engine) == [
        ("Raj", "fake mode changed", "northwind", "Normal", "Never starts", True),
        ("Raj", "fake mode changed", "northwind", "Never starts", "Out of money", True),
    ]


async def test_saving_the_mode_it_already_has_writes_no_record(client, engine):
    assert (await _set_mode(client, "normal")).json() == {"mode": "normal"}
    assert await _records(engine) == []


async def test_a_viewer_cannot_change_the_mode(client, engine):
    await _become_viewer(client, engine)
    assert (await _set_mode(client, "slow")).status_code == 403
    assert _fake_mode(client) == "normal"
    assert await _records(engine) == []


async def test_the_mode_stays_when_its_record_cannot_be_saved(client, engine):
    async with _audit_refuses_records(engine):
        with pytest.raises(IntegrityError):
            await _set_mode(client, "slow")
    assert _fake_mode(client) == "normal"


async def test_two_saves_at_once_leave_records_that_follow_on(client, engine):
    async with audit_saves_slowly(engine):
        await asyncio.gather(_set_mode(client, "slow"), _set_mode(client, "error"))
    first, second = await _records(engine)
    assert (first[3], second[3]) == ("Normal", first[4])
    assert second[4] == mode_words(_fake_mode(client))


def _switch(client, provider, direction):
    return client.post(f"/api/providers/{provider}/{direction}")


async def _down(client) -> dict[str, bool]:
    listed = (await client.get("/api/providers")).json()["providers"]
    return {provider["name"]: provider["is_down"] for provider in listed}


async def test_the_list_has_each_provider_its_models_and_the_fake_mode(client):
    await _set_mode(client, "slow")

    def provider(name, label, model, mode=None):
        return {"name": name, "label": label, "is_down": False, "models": [model], "mode": mode}

    assert (await client.get("/api/providers")).json() == {
        "providers": [
            provider("openai", "OpenAI", "gpt-6-luna"),
            provider("anthropic", "Anthropic", "claude-haiku-5-5"),
            provider("northwind", "Northwind AI", "northwind-1", "slow"),
        ]
    }


@pytest.mark.parametrize("name", ["openai", "anthropic"])
async def test_marking_down_and_up_is_saved_and_in_the_audit(client, engine, name):
    marked = await _switch(client, name, "down")
    assert (marked.status_code, marked.json()["name"], marked.json()["is_down"]) == (200, name, True)
    assert (await _down(client))[name] is True

    assert (await _switch(client, name, "up")).json()["is_down"] is False
    assert (await _down(client))[name] is False
    assert await _records(engine) == [
        ("Raj", "company marked down", name, "up", "down", True),
        ("Raj", "company marked up", name, "down", "up", True),
    ]


@pytest.mark.parametrize(
    "provider, direction, status, message",
    [
        ("northwind", "down", 400, "Northwind AI can't be marked down: it has its own modes"),
        ("northwind", "up", 400, "Northwind AI can't be marked down: it has its own modes"),
        ("mistral", "down", 404, "There is no such provider"),
        ("%00", "down", 404, "There is no such provider"),
        ("openai", "up", 409, "OpenAI is already up"),
    ],
)
async def test_a_switch_that_does_not_fit_is_refused(client, engine, provider, direction, status, message):
    answer = await _switch(client, provider, direction)
    assert (answer.status_code, answer.json()["error"]["message"]) == (status, message)
    assert await _records(engine) == []


async def test_a_viewer_sees_the_providers_but_cannot_switch_them(client, engine):
    await _become_viewer(client, engine)
    assert (await _switch(client, "openai", "down")).status_code == 403
    assert (await _down(client))["openai"] is False
    assert await _records(engine) == []


async def test_the_switch_stays_when_its_record_cannot_be_saved(client, engine):
    async with _audit_refuses_records(engine):
        with pytest.raises(IntegrityError):
            await _switch(client, "openai", "down")
    assert (await _down(client))["openai"] is False


async def test_two_admins_marking_down_at_once_give_one_record(client, engine):
    hold = "SELECT 1 FROM ai_providers WHERE name = 'openai' FOR UPDATE"
    answers = await at_once(engine, hold, _switch(client, "openai", "down"), _switch(client, "openai", "down"))
    assert sorted(answer.status_code for answer in answers) == [200, 409]
    assert len(await _records(engine)) == 1


async def test_a_switch_that_had_to_wait_is_recorded_with_the_time_it_happened(client, engine):
    async with engine.connect() as holder, engine.connect() as watcher:
        await holder.execute(text("SELECT 1 FROM ai_providers WHERE name = 'openai' FOR UPDATE"))
        press = asyncio.create_task(_switch(client, "openai", "down"))
        await wait_for_blocked(watcher, [press])
        its_turn = datetime.now(UTC)
        await holder.commit()
        await press
        assert await watcher.scalar(text('SELECT "when" FROM audit_records')) >= its_turn
