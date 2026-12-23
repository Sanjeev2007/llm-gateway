"""Tasks 46 to 48: an admin creates, sees and cancels an app's key."""
import asyncio
from datetime import datetime

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from app.audit import add_audit_record
from tests.helpers import another_browser, running_gateway, send, set_person, sign_up, wait_for_blocked


@pytest.fixture
async def admin(engine, app_key):
    """Raj's browser. He's the admin. There's one app, "Survey chat", with one working key."""
    async with running_gateway() as running:
        await sign_up(running)
        yield running


@pytest.fixture
async def viewer(admin, engine):
    """Mia's browser. She's a viewer."""
    async with another_browser(admin) as browser:
        await sign_up(browser, "Mia", "mia@example.com")
        await set_person(engine, "Mia", "status", "approved")
        yield browser


@pytest.fixture
async def no_key(admin, engine):
    """The app has never had a key."""
    await _change(engine, "DELETE FROM keys")


async def _act(browser, action, app_id=1):
    return await browser.post(f"/api/apps/{app_id}/key/{action}")


async def _change(engine, statement):
    async with engine.begin() as conn:
        await conn.execute(text(statement))


async def _rows(engine, query):
    async with engine.connect() as conn:
        return [tuple(row) for row in await conn.execute(text(query))]


async def _records(engine):
    return await _rows(engine, 'SELECT who, what, app_id, key_id, "when" FROM audit_records ORDER BY id')


async def _two_at_once(engine, admin, action):
    """Two admins press the same button. Gives the answers, the lower status first."""
    # The app's row is held until both requests wait for it, so they really overlap.
    async with engine.connect() as gate, engine.connect() as watcher:
        await gate.execute(text("SELECT 1 FROM apps FOR UPDATE"))
        requests = [asyncio.create_task(_act(admin, action)) for _ in range(2)]
        await wait_for_blocked(watcher, requests)
        await gate.rollback()
        answers = await asyncio.gather(*requests)
    return sorted(answers, key=lambda answer: answer.status_code)


def _refusal(answer):
    return answer.status_code, answer.json()["error"]["type"], answer.json()["error"]["message"]


# --- All actions ---

ACTIONS = ["create"]


@pytest.mark.parametrize("action", ACTIONS)
async def test_a_viewer_is_refused_and_nothing_changes(viewer, engine, action):
    before = await _rows(engine, "SELECT * FROM keys")
    assert _refusal(await _act(viewer, action)) == (403, "not_allowed", "Only admins can do this")
    assert await _rows(engine, "SELECT * FROM keys") == before
    assert await _records(engine) == []


@pytest.mark.parametrize("action", ACTIONS)
async def test_an_unknown_app_is_not_found(admin, action):
    assert _refusal(await _act(admin, action, app_id=99)) == (404, "not_found", "There is no such app")


@pytest.mark.parametrize("action", ACTIONS)
async def test_an_app_id_no_app_can_have_is_a_bad_request(admin, action):
    assert (await _act(admin, action, app_id=2**31)).status_code == 400


@pytest.mark.parametrize("action", ACTIONS)
async def test_a_deleted_app_is_refused(admin, engine, action):
    await _change(engine, "UPDATE apps SET deleted = true")
    assert _refusal(await _act(admin, action)) == (409, "out_of_date", "This app was deleted")
    assert await _records(engine) == []


@pytest.fixture
def audit_fails(monkeypatch):
    """The database refuses the audit record: it has no "what"."""
    monkeypatch.setattr(
        "app.keys.add_audit_record", lambda session, **filled: add_audit_record(session, **filled | {"what": None})
    )


# --- Task 46: create ---


async def test_a_new_key_is_given_in_full_and_works(admin, no_key):
    answer = await _act(admin, "create")
    assert answer.status_code == 200
    assert (await send(admin, answer.json()["key"])).status_code == 200


async def test_an_app_with_a_working_key_gets_no_second_one(admin, app_key, engine):
    assert _refusal(await _act(admin, "create")) == (409, "out_of_date", "cancel the old key first")
    assert await _rows(engine, "SELECT count(*) FROM keys") == [(1,)]
    assert await _records(engine) == []
    assert (await send(admin, app_key)).status_code == 200


async def test_of_two_admins_creating_at_once_one_gets_a_key(admin, no_key, engine):
    created, refused = await _two_at_once(engine, admin, "create")
    assert (await send(admin, created.json()["key"])).status_code == 200
    assert _refusal(refused) == (409, "out_of_date", "cancel the old key first")
    assert len(await _records(engine)) == 1


async def test_the_audit_has_the_new_keys_id_and_never_the_key(admin, no_key, engine):
    now = datetime.now().astimezone()
    admin.app.state.clock.now = lambda: now
    key = (await _act(admin, "create")).json()["key"]
    [(key_id, stored)] = await _rows(engine, "SELECT id, key FROM keys")
    assert await _records(engine) == [("Raj", "key created", 1, key_id, now)]
    saved = str(await _rows(engine, "SELECT * FROM audit_records"))
    assert key not in saved and stored not in saved


async def test_no_key_is_made_when_its_record_fails(admin, no_key, engine, audit_fails):
    with pytest.raises(IntegrityError):
        await _act(admin, "create")
    assert await _rows(engine, "SELECT count(*) FROM keys") == [(0,)]
