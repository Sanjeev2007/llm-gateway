"""Task 50: an admin removes a developer from an app, and the app's key is replaced."""
import asyncio

import pytest
from sqlalchemy import text

from app import developers
from tests.helpers import another_browser, running_gateway, send, set_person, sign_up, wait_for_blocked

SAM = {"id": 1, "name": "Sam", "email": "sam@example.com"}
LEA = {"id": 2, "name": "Lea", "email": "lea@example.com"}


@pytest.fixture
async def admin(engine, app_key):
    """Raj's browser. He's the admin. Sam is on "Survey chat" (1), which has a key. Nobody is on "Rocket" (2)."""
    async with running_gateway() as running:
        await sign_up(running)
        await _change(engine, "INSERT INTO apps (name) VALUES ('Rocket')")
        await _add(running, SAM)
        yield running


async def _add(browser, developer, app_id=1):
    body = {"name": developer["name"], "email": developer["email"]}
    return await browser.post(f"/api/apps/{app_id}/developers", json=body)


async def _remove(browser, developer_id=1, app_id=1, key_id=1):
    """`key_id` is the app's working key as the admin saw it."""
    return await browser.post(f"/api/apps/{app_id}/developers/{developer_id}/remove", json={"key_id": key_id})


async def _change(engine, statement):
    async with engine.begin() as conn:
        await conn.execute(text(statement))


async def _rows(engine, query):
    async with engine.connect() as conn:
        return [tuple(row) for row in await conn.execute(text(query))]


async def _developers(engine):
    return await _rows(engine, "SELECT id, name, email FROM developers ORDER BY id")


async def _links(engine):
    return await _rows(engine, "SELECT app_id, developer_id FROM developer_app ORDER BY 1, 2")


async def _keys(engine):
    return await _rows(engine, "SELECT id, cancelled FROM keys ORDER BY id")


async def _records(engine):
    """What happened after the fixture added Sam."""
    return await _rows(
        engine,
        "SELECT who, what, app_id, key_id, developer_name, developer_email FROM audit_records WHERE id > 1 ORDER BY id",
    )


async def _in_turn(engine, first, second):
    """Send two requests at once, of which `first` surely gets the app's or the developers' lock first."""
    async with engine.connect() as gate, engine.connect() as watcher:
        await gate.execute(text("LOCK TABLE developers IN SHARE ROW EXCLUSIVE MODE"))
        requests = [asyncio.create_task(first)]
        await wait_for_blocked(watcher, requests)
        requests.append(asyncio.create_task(second))
        await wait_for_blocked(watcher, requests)
        await gate.rollback()
        return await asyncio.gather(*requests)


def _refusal(answer):
    return answer.status_code, answer.json()["error"]["type"], answer.json()["error"]["message"]


# --- The key is replaced ---


async def test_the_old_key_is_refused_and_a_new_one_works(admin, engine, app_key):
    await _add(admin, LEA)
    answer = await _remove(admin)
    assert (answer.status_code, answer.json()) == (200, {"developers": [LEA], "new_key_made": True})
    assert (await send(admin, app_key)).json()["error"]["message"] == "key cancelled"
    new_key = (await admin.post("/api/apps/1/key/show")).json()["key"]
    assert (await send(admin, new_key)).status_code == 200


async def test_the_audit_has_the_removal_and_both_keys(admin, engine):
    await _remove(admin)
    assert await _records(engine) == [
        ("Raj", "developer removed", 1, None, "Sam", "sam@example.com"),
        ("Raj", "key cancelled", 1, 1, None, None),
        ("Raj", "key created", 1, 2, None, None),
    ]


async def test_an_app_without_a_working_key_gets_no_new_one(admin, engine):
    await _change(engine, "UPDATE keys SET cancelled = true")
    answer = await _remove(admin, key_id=None)
    assert (answer.status_code, answer.json()) == (200, {"developers": [], "new_key_made": False})
    assert await _keys(engine) == [(1, True)]
    assert [record[1] for record in await _records(engine)] == ["developer removed"]


# --- Who stays in the list ---


async def test_the_only_developer_can_be_removed_and_a_new_one_added_later(admin, engine):
    assert (await _remove(admin)).json() == {"developers": [], "new_key_made": True}
    assert await _keys(engine) == [(1, True), (2, False)]
    assert await _developers(engine) == []
    assert (await _add(admin, LEA)).json() == {"developers": [LEA]}


async def test_someone_on_another_app_stays_there_and_only_this_apps_key_changes(admin, engine):
    await _add(admin, SAM, app_id=2)
    await admin.post("/api/apps/2/key/create")
    await _remove(admin)
    assert await _developers(engine) == [(1, "Sam", "sam@example.com")]
    assert await _links(engine) == [(2, 1)]
    assert await _rows(engine, "SELECT app_id, cancelled FROM keys ORDER BY id") == [
        (1, True), (2, False), (1, False),
    ]


# --- The key changed since the admin saw it ---


@pytest.mark.parametrize(
    ("meanwhile", "seen"),
    [(("cancel", "create"), 1), (("cancel",), 1), ((), None), (("cancel", "create"), None)],
    ids=["replaced", "cancelled", "there-is-one", "one-was-made"],
)
async def test_a_key_that_changed_meanwhile_removes_nobody(admin, engine, meanwhile, seen):
    for change in meanwhile:
        await admin.post(f"/api/apps/1/key/{change}", json={"key_id": 1})
    keys, records = await _keys(engine), await _records(engine)

    answer = await _remove(admin, key_id=seen)

    assert _refusal(answer) == (409, "out_of_date", "This app's key changed meanwhile")
    assert await _developers(engine) == [(1, "Sam", "sam@example.com")]
    assert await _links(engine) == [(1, 1)]
    assert (await _keys(engine), await _records(engine)) == (keys, records)


async def test_the_key_the_admin_saw_must_be_named(admin, engine):
    answer = await admin.post("/api/apps/1/developers/1/remove", json={})
    assert (answer.status_code, answer.json()["error"]["type"]) == (400, "bad_request")
    assert await _links(engine) == [(1, 1)]


# --- Refusals ---


async def test_someone_who_is_not_on_the_app_is_not_found(admin, engine):
    await _add(admin, LEA, app_id=2)
    for developer_id in (LEA["id"], 9):
        assert _refusal(await _remove(admin, developer_id)) == (404, "not_found", "This developer isn't on this app")
    assert await _keys(engine) == [(1, False)]
    assert await _links(engine) == [(1, 1), (2, 2)]


async def test_an_unknown_or_deleted_app_is_refused(admin, engine):
    assert _refusal(await _remove(admin, app_id=9)) == (404, "not_found", "There is no such app")
    await _change(engine, "UPDATE apps SET deleted = true")
    assert _refusal(await _remove(admin)) == (409, "out_of_date", "This app was deleted")
    assert await _links(engine) == [(1, 1)]


@pytest.mark.parametrize("address", ["/api/apps/1/developers/{}/remove", "/api/developers/{}/email"])
@pytest.mark.parametrize("developer_id", [-3_000_000_000, 0, 2**31])
async def test_an_id_no_developer_can_have_is_a_bad_request(admin, address, developer_id):
    answer = await admin.post(address.format(developer_id), json={"email": "new@example.com"})
    assert (answer.status_code, answer.json()["error"]["type"]) == (400, "bad_request")


async def test_a_viewer_is_refused(admin, engine):
    async with another_browser(admin) as viewer:
        await sign_up(viewer, "Mia", "mia@example.com")
        await set_person(engine, "Mia", "status", "approved")
        answer = await _remove(viewer)
    assert _refusal(answer) == (403, "not_allowed", "Only admins can do this")
    assert await _links(engine) == [(1, 1)]
    assert await _keys(engine) == [(1, False)]


async def test_a_forced_error_saves_nothing(admin, engine, monkeypatch):
    add_key = developers.add_key

    async def save_then_fail(*args):
        await add_key(*args)  # everything is in the database when it fails
        raise RuntimeError("forced")

    monkeypatch.setattr(developers, "add_key", save_then_fail)
    with pytest.raises(RuntimeError, match="forced"):
        await _remove(admin)
    assert await _developers(engine) == [(1, "Sam", "sam@example.com")]
    assert await _links(engine) == [(1, 1)]
    assert await _keys(engine) == [(1, False)]
    assert await _records(engine) == []


# --- Two admins at once ---


async def test_removed_just_before_being_added_to_another_app(admin, engine):
    removed, added = await _in_turn(engine, _remove(admin), _add(admin, SAM, app_id=2))
    assert (removed.status_code, added.status_code) == (200, 200)
    [(new_id, *sam)] = await _developers(engine)  # dropped, then saved again
    assert sam == ["Sam", "sam@example.com"]
    assert await _links(engine) == [(2, new_id)]


async def test_removed_just_after_being_added_to_another_app(admin, engine):
    added, removed = await _in_turn(engine, _add(admin, SAM, app_id=2), _remove(admin))
    assert (added.status_code, removed.status_code) == (200, 200)
    assert await _developers(engine) == [(1, "Sam", "sam@example.com")]
    assert await _links(engine) == [(2, 1)]


async def test_removed_just_before_their_email_is_changed(admin, engine):
    change = admin.post("/api/developers/1/email", json={"email": "new@example.com"})
    removed, changed = await _in_turn(engine, _remove(admin), change)
    assert removed.status_code == 200
    assert _refusal(changed) == (404, "not_found", "There is no such developer")
    assert await _developers(engine) == []


async def test_removed_just_after_their_email_is_changed(admin, engine):
    change = admin.post("/api/developers/1/email", json={"email": "new@example.com"})
    changed, removed = await _in_turn(engine, change, _remove(admin))
    assert (changed.status_code, removed.status_code) == (200, 200)
    assert (await _records(engine))[1] == ("Raj", "developer removed", 1, None, "Sam", "new@example.com")
    assert await _developers(engine) == []


async def test_removed_twice_at_once_changes_the_key_once(admin, engine):
    first, second = await _in_turn(engine, _remove(admin), _remove(admin))
    assert first.status_code == 200
    assert _refusal(second) == (404, "not_found", "This developer isn't on this app")
    assert await _keys(engine) == [(1, True), (2, False)]
