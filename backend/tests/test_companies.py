"""Tasks 60 and 61: the fake provider's mode and the outage switch, admins only and in the audit."""
import asyncio
from contextlib import asynccontextmanager

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from app.providers.northwind import MODES, mode_words
from tests.helpers import running_gateway, set_person, sign_up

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


@asynccontextmanager
async def _audit_saves_slowly(engine):
    """A save of a record takes long enough for a second change to arrive meanwhile."""
    async with engine.begin() as conn:
        await conn.execute(
            text(
                "CREATE FUNCTION slow_record() RETURNS trigger LANGUAGE plpgsql "
                "AS 'BEGIN PERFORM pg_sleep(0.2); RETURN NEW; END'"
            )
        )
        await conn.execute(
            text("CREATE TRIGGER slow_record BEFORE INSERT ON audit_records FOR EACH ROW EXECUTE FUNCTION slow_record()")
        )
    try:
        yield
    finally:
        async with engine.begin() as conn:
            await conn.execute(text("DROP FUNCTION slow_record CASCADE"))


def _set_mode(client, mode):
    return client.put("/api/companies/northwind/mode", json={"mode": mode})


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
    async with _audit_saves_slowly(engine):
        await asyncio.gather(_set_mode(client, "slow"), _set_mode(client, "error"))
    first, second = await _records(engine)
    assert (first[3], second[3]) == ("Normal", first[4])
    assert second[4] == mode_words(_fake_mode(client))
