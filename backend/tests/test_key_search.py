"""Task 55: an admin finds apps by a part of their key."""
from cryptography.fernet import Fernet
import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from app.audit import add_audit_record
from app.key_lock import lock_key
from tests.helpers import another_browser, running_gateway, set_person, sign_up

OLD_KEY = "gw_oldAAAAsharedBBBB"
KEY = "gw_newCCCCsharedDDDD"
DELETED_APPS_KEY = "gw_delEEEEuniqueFFFF"
TOO_SHORT = (400, "bad_request", "Type at least 3 characters of the key, not counting gw_")


@pytest.fixture
async def admin(engine, key_secret):
    """Raj's browser. App 1 has a cancelled key (1) and a working one (2). App 2 is deleted, with key 3."""
    async with engine.begin() as conn:
        await conn.execute(text("INSERT INTO apps (name, deleted) VALUES ('Survey chat', false), ('Old pilot', true)"))
        for key, app_id, cancelled in ((OLD_KEY, 1, True), (KEY, 1, False), (DELETED_APPS_KEY, 2, True)):
            await conn.execute(
                text("INSERT INTO keys (key, app_id, cancelled) VALUES (:k, :a, :c)"),
                {"k": lock_key(key), "a": app_id, "c": cancelled},
            )
    async with running_gateway() as running:
        await sign_up(running)
        yield running


async def _search(browser, part):
    return await browser.post("/api/keys/search", json={"part": part})


async def _matches(browser, part):
    answer = await _search(browser, part)
    assert answer.status_code == 200
    return [(match["app_id"], match["cancelled"]) for match in answer.json()["matches"]]


async def _looks(engine):
    async with engine.connect() as conn:
        rows = await conn.execute(text("SELECT who, what, app_id, key_id FROM audit_records ORDER BY id"))
        return [tuple(row) for row in rows]


def _refusal(answer):
    return answer.status_code, answer.json()["error"]["type"], answer.json()["error"]["message"]


@pytest.mark.parametrize("part", ["CCsh", "gw_new", "DDD", KEY, f"  {KEY}\n", "w_newC", "_newC"])
async def test_any_part_of_a_key_finds_its_app_and_is_one_look(admin, engine, part):
    answer = await _search(admin, part)

    assert (answer.status_code, answer.json()) == (200, {"matches": [{"app_id": 1, "cancelled": False}]})
    assert await _looks(engine) == [("Raj", "key looked at", 1, 2)]


async def test_every_key_that_matches_is_found_and_is_a_look_of_its_own(admin, engine):
    assert await _matches(admin, "shared") == [(1, True), (1, False)]
    assert await _looks(engine) == [("Raj", "key looked at", 1, 1), ("Raj", "key looked at", 1, 2)]


async def test_the_key_of_a_deleted_app_is_found(admin):
    assert await _matches(admin, "unique") == [(2, True)]


@pytest.mark.parametrize("part", ["nothing", "SHARED"])
async def test_no_match_is_no_look(admin, engine, part):
    assert await _matches(admin, part) == []
    assert await _looks(engine) == []


# The end of "gw_" doesn't count either: "w_n" or "_ne" would match by one or two characters of a key.
@pytest.mark.parametrize("part", ["", "ne", " ne ", "gw", "gw_", "gw_ne", " gw_ne ", "w_n", "w_ne", "_ne", " _ne "])
async def test_too_short_a_part_is_refused(admin, engine, part):
    assert _refusal(await _search(admin, part)) == TOO_SHORT
    assert await _looks(engine) == []


async def test_a_viewer_is_refused(admin, engine):
    async with another_browser(admin) as viewer:
        await sign_up(viewer, "Mia", "mia@example.com")
        await set_person(engine, "Mia", "status", "approved")

        assert _refusal(await _search(viewer, "shared")) == (403, "not_allowed", "Only admins can do this")
    assert await _looks(engine) == []


async def test_a_key_locked_with_another_secret_is_skipped(admin, engine):
    async with engine.begin() as conn:
        locked = lock_key("gw_otherXXXXshared", Fernet.generate_key().decode())
        await conn.execute(text("UPDATE keys SET key = :k WHERE id = 1"), {"k": locked})

    assert await _matches(admin, "shared") == [(1, False)]


async def test_nothing_is_answered_when_the_looks_cannot_be_saved(admin, monkeypatch):
    # The database refuses the audit record: it has no "what".
    monkeypatch.setattr(
        "app.keys.add_audit_record", lambda session, **filled: add_audit_record(session, **filled | {"what": None})
    )
    with pytest.raises(IntegrityError):
        await _search(admin, "shared")
