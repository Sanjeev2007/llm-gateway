"""Task 45: an admin renames an app."""
import asyncio

import pytest
from sqlalchemy import text

from tests.helpers import another_browser, running_gateway, send, set_person, sign_up, wait_for_blocked

TAKEN = {"error": {"type": "already_taken", "message": "app name already taken"}}


@pytest.fixture
async def admin(engine, app_key):
    """Raj's browser. He's the admin. There's one app, "Survey chat", with a key."""
    async with running_gateway() as running:
        await sign_up(running)
        yield running


async def _rename(browser, name, app_id=1):
    return await browser.post(f"/api/apps/{app_id}/rename", json={"name": name})


async def _rows(engine, query):
    async with engine.connect() as conn:
        return [tuple(row) for row in await conn.execute(text(query))]


async def _add_app(engine, name):
    async with engine.begin() as conn:
        await conn.execute(text("INSERT INTO apps (name) VALUES (:n)"), {"n": name})


async def _names(engine):
    return [name for (name,) in await _rows(engine, "SELECT name FROM apps ORDER BY id")]


async def _renames(engine):
    return await _rows(
        engine,
        'SELECT who, app_id, "from", "to" FROM audit_records WHERE what = \'app renamed\' ORDER BY id',
    )


def _new_app(name):
    companies = ["openai", "anthropic", "northwind"]
    return {
        "name": name,
        "developers": [{"name": "Sam", "email": "sam@example.com"}],
        "budgets": [{"company": company, "monthly_amount": "1", "alert_amount": None} for company in companies],
    }


def _refusal(answer):
    return answer.status_code, answer.json()["error"]["type"], answer.json()["error"]["message"]


async def test_old_requests_show_the_new_name_and_keep_their_ids(admin, engine, app_key):
    await send(admin, app_key)
    query = "SELECT r.request_id, a.name FROM requests r JOIN keys k ON k.id = key_id JOIN apps a ON a.id = app_id"
    [(request_id, _)] = await _rows(engine, query)
    assert request_id.startswith("survey-chat_")

    answer = await _rename(admin, "Rocket")
    assert (answer.status_code, answer.json()) == (200, {"id": 1, "name": "Rocket"})
    assert await _rows(engine, query) == [(request_id, "Rocket")]
    assert await _renames(engine) == [("Raj", 1, "Survey chat", "Rocket")]


async def test_old_names_stay_taken_for_other_apps_but_not_for_the_app_itself(admin, engine):
    await _add_app(engine, "Pilot")
    await _rename(admin, "Rocket")
    await _rename(admin, "Comet")
    for old_name in ["survey-chat", "ROCKET!"]:
        assert _refusal(await _rename(admin, old_name, app_id=2)) == (409, "already_taken", "app name already taken")
        new_app = await admin.post("/api/apps", json=_new_app(old_name))
        assert (new_app.status_code, new_app.json()) == (409, TAKEN)
    assert await _names(engine) == ["Comet", "Pilot"]

    assert (await _rename(admin, "Survey chat")).status_code == 200
    assert await _names(engine) == ["Survey chat", "Pilot"]


async def test_only_capitals_and_symbols_can_be_changed(admin, engine):
    assert (await _rename(admin, "Survey-Chat!")).status_code == 200
    assert await _names(engine) == ["Survey-Chat!"]
    assert await _renames(engine) == [("Raj", 1, "Survey chat", "Survey-Chat!")]


async def test_the_same_name_again_changes_nothing(admin, engine):
    answer = await _rename(admin, "Survey chat")
    assert (answer.status_code, answer.json()) == (200, {"id": 1, "name": "Survey chat"})
    assert await _renames(engine) == []


@pytest.mark.parametrize(
    ("name", "refusal"),
    [
        ("PILOT!", (409, "already_taken", "app name already taken")),
        ("Invalid", (409, "already_taken", "app name already taken")),
        ("!!!", (400, "bad_request", "an app name needs at least one letter or number")),
        ("  ", (400, "bad_request", "name needed")),
    ],
)
async def test_a_name_that_cannot_be_had_is_refused(admin, engine, name, refusal):
    await _add_app(engine, "Pilot")
    assert _refusal(await _rename(admin, name)) == refusal
    assert await _names(engine) == ["Survey chat", "Pilot"]
    assert await _renames(engine) == []


async def test_of_two_renames_to_one_name_at_once_one_gets_it(admin, engine):
    await _add_app(engine, "Pilot")
    async with engine.connect() as other, engine.connect() as watcher:
        # The other app's rename has saved the name but isn't finished.
        await other.execute(text("UPDATE apps SET name = 'Rocket' WHERE id = 2"))
        request = asyncio.create_task(_rename(admin, "rocket"))
        await wait_for_blocked(watcher, [request])
        await other.commit()
        answer = await request
    assert (answer.status_code, answer.json()) == (409, TAKEN)
    assert await _names(engine) == ["Survey chat", "Rocket"]
    assert await _renames(engine) == []


async def test_an_unknown_or_deleted_app_is_refused(admin, engine):
    assert _refusal(await _rename(admin, "Rocket", app_id=9)) == (404, "not_found", "There is no such app")
    async with engine.begin() as conn:
        await conn.execute(text("UPDATE apps SET deleted = true"))
    assert _refusal(await _rename(admin, "Rocket")) == (409, "out_of_date", "This app was deleted")
    assert await _names(engine) == ["Survey chat"]


async def test_a_viewer_cannot_rename_an_app(admin, engine):
    async with another_browser(admin) as viewer:
        await sign_up(viewer, "Mia", "mia@example.com")
        await set_person(engine, "Mia", "status", "approved")
        answer = await _rename(viewer, "Rocket")
    assert (answer.status_code, answer.json()["error"]["type"]) == (403, "not_allowed")
    assert await _names(engine) == ["Survey chat"]
