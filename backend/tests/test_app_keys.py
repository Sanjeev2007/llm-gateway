"""Tasks 46 to 48: an admin creates, sees and cancels an app's key."""
import asyncio
from datetime import date, datetime

from cryptography.fernet import Fernet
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


async def _act(browser, action, app_id=1, key_id=1):
    body = {"key_id": key_id} if action == "cancel" else None
    return await browser.post(f"/api/apps/{app_id}/key/{action}", json=body)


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


async def _page(browser, app_id=1):
    return (await browser.get(f"/api/apps/{app_id}")).json()


def _refusal(answer):
    return answer.status_code, answer.json()["error"]["type"], answer.json()["error"]["message"]


# --- All actions ---

ACTIONS = ["create", "show", "cancel"]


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
@pytest.mark.parametrize("app_id", [-3000000000, 0, 2**31])
async def test_an_app_id_no_app_can_have_is_a_bad_request(admin, action, app_id):
    assert (await _act(admin, action, app_id)).status_code == 400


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


# --- Task 47: see ---


async def test_two_looks_are_two_records_and_the_page_shows_the_last(admin, app_key, engine):
    times = [datetime(2026, 12, 23, hour, 15).astimezone() for hour in (9, 10)]
    for time in times:
        admin.app.state.clock.now = lambda time=time: time
        answer = await _act(admin, "show")
        assert (answer.status_code, answer.json()) == (200, {"key": app_key})
    assert await _records(engine) == [("Raj", "key looked at", 1, 1, time) for time in times]
    key = (await _page(admin))["key"]
    assert (datetime.fromisoformat(key["last_looked_at"]), key["last_looked_by"]) == (times[1], "Raj")


async def test_the_page_of_an_app_whose_key_nobody_looked_at(admin, app_key):
    start = app_key[:7] + "…"
    assert await _page(admin) == {
        "id": 1, "name": "Survey chat", "deleted": False, "last_used": None,
        "key": {"id": 1, "start": start, "last_looked_at": None, "last_looked_by": None},
        "cancelled_keys": [],
        "price_list": "real",
        "developers": [],
        "budgets": [
            {
                "company": "northwind", "monthly_amount": "50.00", "alert_amount": "10.00",
                "left": "50.00", "reserved": "0.00",
                "months": [{"starts_on": str(date.today()), "added": "50.00", "spent": "0.00", "ended": False}],
            }
        ],
        "limits": {"requests_per_minute": 60, "tokens_per_minute": 60000, "max_running": 5},
    }


async def test_a_viewer_gets_only_the_start_of_the_key(admin, viewer, app_key):
    await _act(admin, "show")
    assert (await _page(viewer))["key"] == {"id": 1, "start": app_key[:7] + "…"}


async def test_an_app_without_a_working_key_has_none_to_see(admin, no_key, engine):
    assert _refusal(await _act(admin, "show")) == (404, "not_found", "This app has no working key")
    assert await _records(engine) == []
    assert (await _page(admin))["key"] is None


async def test_the_key_is_not_given_when_the_look_cannot_be_saved(admin, app_key, audit_fails):
    with pytest.raises(IntegrityError):
        await _act(admin, "show")


async def test_a_key_locked_with_another_secret_is_refused_plainly(admin, engine, monkeypatch):
    monkeypatch.setenv("GATEWAY_KEY_SECRET", Fernet.generate_key().decode())
    assert _refusal(await _act(admin, "show")) == (500, "key_unreadable", "This key can't be shown")
    assert await _records(engine) == []
    assert (await _page(admin))["key"]["start"] is None  # the rest of the page still opens


async def test_the_page_of_an_unknown_app_is_not_found(admin):
    assert _refusal(await admin.get("/api/apps/99")) == (404, "not_found", "There is no such app")


# --- Task 48: cancel ---


async def _message(client, key):
    """What an app gets for a request with this key: the refusal, or None for a reply."""
    return (await send(client, key)).json().get("error", {}).get("message")


async def test_a_cancelled_key_is_refused_at_the_next_request(admin, app_key, engine):
    now = datetime.now().astimezone()
    admin.app.state.clock.now = lambda: now
    assert await _message(admin, app_key) is None
    assert (await _act(admin, "cancel")).status_code == 204
    assert await _message(admin, app_key) == "key cancelled"
    assert await _records(engine) == [("Raj", "key cancelled", 1, 1, now)]
    assert (await _page(admin))["key"] is None  # nothing new is made


async def test_an_old_page_cannot_cancel_a_key_it_never_showed(admin, app_key, engine):
    await _act(admin, "cancel", key_id=1)
    new_key = (await _act(admin, "create")).json()["key"]
    before = await _records(engine)
    refused = await _act(admin, "cancel", key_id=1)  # another admin's page still shows key 1
    assert _refusal(refused) == (409, "out_of_date", "This key was replaced by a new one")
    assert await _message(admin, new_key) is None
    assert await _records(engine) == before


@pytest.mark.parametrize("body", [{}, {"key_id": None}, {"key_id": "x"}])
async def test_cancel_without_a_proper_key_id_is_a_bad_request(admin, app_key, body):
    answer = await admin.post("/api/apps/1/key/cancel", json=body)
    assert (answer.status_code, answer.json()["error"]["type"]) == (400, "bad_request")
    assert await _message(admin, app_key) is None


async def test_only_the_newest_key_works(admin, app_key):
    keys = [app_key]
    for key_id in (1, 2):
        await _act(admin, "cancel", key_id=key_id)
        keys.append((await _act(admin, "create")).json()["key"])
    assert [await _message(admin, key) for key in keys] == ["key cancelled", "key cancelled", None]


async def test_cancelled_keys_stay_listed_newest_first_with_who_and_when(admin, viewer, app_key):
    await _act(admin, "show")
    first_time, second_time = (datetime(2026, 12, 23, hour, 15).astimezone() for hour in (9, 10))
    admin.app.state.clock.now = lambda: first_time
    await _act(admin, "cancel")
    second = (await _act(admin, "create")).json()["key"]
    admin.app.state.clock.now = lambda: second_time
    await _act(admin, "cancel", key_id=2)
    third = (await _act(admin, "create")).json()["key"]

    page = await _page(admin)
    # The look was at the first key, so nobody has looked at this one.
    assert page["key"] == {"id": 3, "start": third[:7] + "…", "last_looked_at": None, "last_looked_by": None}
    listed = [
        (key["start"], key["cancelled_by"], datetime.fromisoformat(key["cancelled_at"]))
        for key in page["cancelled_keys"]
    ]
    assert listed == [(second[:7] + "…", "Raj", second_time), (app_key[:7] + "…", "Raj", first_time)]
    assert (await _page(viewer))["cancelled_keys"] == page["cancelled_keys"]


async def test_a_key_cancelled_before_the_audit_existed_has_no_who_and_when(admin, app_key, engine):
    await _change(engine, "UPDATE keys SET cancelled = true")
    assert (await _page(admin))["cancelled_keys"] == [
        {"id": 1, "start": app_key[:7] + "…", "cancelled_by": None, "cancelled_at": None}
    ]


async def test_an_app_without_a_working_key_has_none_to_cancel(admin, no_key, engine):
    assert _refusal(await _act(admin, "cancel")) == (404, "not_found", "This app has no working key")
    assert await _records(engine) == []


async def test_of_two_admins_cancelling_at_once_the_second_is_told(admin, engine):
    cancelled, refused = await _two_at_once(engine, admin, "cancel")
    assert cancelled.status_code == 204
    assert _refusal(refused) == (404, "not_found", "This app has no working key")
    assert len(await _records(engine)) == 1


async def test_the_key_keeps_working_when_the_cancel_record_fails(admin, app_key, audit_fails):
    with pytest.raises(IntegrityError):
        await _act(admin, "cancel")
    assert await _message(admin, app_key) is None


async def test_old_requests_still_lead_to_their_app_and_key(admin, app_key, engine):
    old = (await send(admin, app_key)).json()["id"]
    await _act(admin, "cancel")
    new_key = (await _act(admin, "create")).json()["key"]
    new = (await send(admin, new_key)).json()["id"]
    sent_by = await _rows(
        engine,
        "SELECT r.request_id, a.name, k.id, k.cancelled FROM requests r"
        " JOIN keys k ON k.id = r.key_id JOIN apps a ON a.id = k.app_id ORDER BY k.id",
    )
    assert sent_by == [(old, "Survey chat", 1, True), (new, "Survey chat", 2, False)]
