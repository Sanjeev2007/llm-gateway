"""Task 42: what the People page and one person's page read."""
from datetime import datetime, timedelta

import pytest
from sqlalchemy import event, text

from app.core.db import create_session_factory
from app.services.audit import add_audit_record
from tests.helpers import PASSWORD, another_browser, running_gateway, sign_up

# A moment on the gateway's clock. Each step of a test moves it on by a minute.
START = datetime(2026, 12, 20, 9, 0).astimezone()


class Clock:
    def __init__(self):
        self.time = START

    def __call__(self):
        self.time += timedelta(minutes=1)
        return self.time


@pytest.fixture
async def admin(engine):
    """Raj's browser. He signed up first, so he's the admin."""
    async with running_gateway() as running:
        running.app.state.clock.now = Clock()
        await sign_up(running)
        yield running


async def _join(admin, username):
    """A new person signs up on their own browser and waits."""
    async with another_browser(admin) as browser:
        assert (await sign_up(browser, username, f"{username.lower()}@example.com")).status_code == 200


async def _act(admin, action, username, **extra):
    answer = await admin.post(f"/api/people/{action}", json={"username": username, **extra})
    assert answer.status_code in (200, 204), answer.text


async def _lists(browser):
    answer = await browser.get("/api/people")
    assert answer.status_code == 200, answer.text
    return answer.json()


async def _page(browser, username):
    return await browser.get("/api/people/person", params={"username": username})


def _names(people):
    return [person["username"] for person in people]


def _time(text_):
    return datetime.fromisoformat(text_)


async def test_each_person_is_in_the_right_list_with_the_fields_the_page_shows(admin):
    for username in ("zoe", "Ann", "Bob", "Cat"):
        await _join(admin, username)
    await _act(admin, "approve", "Bob")
    await _act(admin, "remove", "Bob")
    await _act(admin, "approve", "Cat")
    await _join(admin, "Dan")
    await _act(admin, "reject", "Dan")

    lists = await _lists(admin)

    # Longest waiting first, which isn't the order of the alphabet.
    assert _names(lists["waiting"]) == ["zoe", "Ann"]
    assert set(lists["waiting"][0]) == {"username", "email", "signed_up_at"}
    assert _time(lists["waiting"][0]["signed_up_at"]) < _time(lists["waiting"][1]["signed_up_at"])
    # By username, capitals not counting.
    assert lists["people"] == [
        {"username": "Bob", "email": "bob@example.com", "role": "viewer", "status": "removed"},
        {"username": "Cat", "email": "cat@example.com", "role": "viewer", "status": "approved"},
        {"username": "Raj", "email": "raj@example.com", "role": "admin", "status": "approved"},
    ]
    [dan] = lists["blocked"]
    assert dan | {"blocked_at": None} == {
        "username": "Dan", "email": "dan@example.com", "blocked_by": "Raj", "blocked_at": None,
    }
    assert START < _time(dan["blocked_at"]) <= admin.app.state.clock.now.time


async def test_blocked_list_shows_the_last_block_newest_first(admin):
    await _join(admin, "Mia")
    await _act(admin, "reject", "Mia")
    await _act(admin, "unblock", "Mia")
    await _join(admin, "Tom")
    await _act(admin, "approve", "Tom")
    await _act(admin, "role", "Tom", role="admin")
    await _join(admin, "Eve")
    await _act(admin, "reject", "Eve")
    # Mia waits again: her earlier block doesn't keep her on the list.
    lists = await _lists(admin)
    assert (_names(lists["waiting"]), _names(lists["blocked"])) == (["Mia"], ["Eve"])
    async with another_browser(admin) as tom:
        await tom.post("/api/login", json={"username": "Tom", "password": PASSWORD})
        await _act(tom, "reject", "Mia")

    blocked = (await _lists(admin))["blocked"]

    assert [(person["username"], person["blocked_by"]) for person in blocked] == [("Mia", "Tom"), ("Eve", "Raj")]
    assert _time(blocked[0]["blocked_at"]) > _time(blocked[1]["blocked_at"])


async def test_neither_address_reads_or_sends_a_password_hash(admin, engine):
    await _join(admin, "Mia")
    await _join(admin, "Eve")
    await _act(admin, "reject", "Eve")
    async with engine.connect() as conn:
        hashes = (await conn.scalars(text("SELECT password_hash FROM dashboard_users"))).all()
    queries = []
    event.listen(
        admin.app.state.engine.sync_engine, "before_cursor_execute", lambda *args: queries.append(args[2])
    )

    answers = [await admin.get("/api/people"), await _page(admin, "Mia")]

    for answer in answers:
        assert "password" not in answer.text
        assert not any(password_hash in answer.text for password_hash in hashes)
    # The role check's UPDATE hands back whoever is asking, whole. No SELECT of these two addresses reads the hash.
    selects = [query for query in queries if query.startswith("SELECT")]
    assert selects and not any("password_hash" in query for query in selects)


async def test_an_admin_sees_the_changes_about_that_person_newest_first(admin):
    await _join(admin, "Mia")
    await _join(admin, "Tom")
    await _act(admin, "approve", "Mia")
    await _act(admin, "approve", "Tom")
    await _act(admin, "password", "Mia", password="another password")

    page = (await _page(admin, "Mia")).json()

    assert page | {"recent_changes": None} == {
        "username": "Mia", "email": "mia@example.com", "role": "viewer", "status": "approved", "recent_changes": None,
    }
    password, approval = page["recent_changes"]
    assert password | {"id": 0, "when": ""} == {
        "id": 0, "when": "", "who": "Raj", "what": "Set a new password for Mia", "from": None, "to": None,
    }
    assert approval | {"id": 0, "when": ""} == {
        "id": 0, "when": "", "who": "Raj", "what": "Approved Mia as Viewer", "from": "waiting", "to": "approved",
    }
    assert password["id"] > approval["id"]
    assert _time(password["when"]) > _time(approval["when"])


async def test_changes_under_the_same_name_in_other_capitals_are_listed_too(admin, engine):
    # As old entries have it, from when an unblocked "Mia" had to sign up again and could do so as "mia".
    async with create_session_factory(engine)() as session, session.begin():
        for what in ("person rejected", "person unblocked"):
            add_audit_record(session, who="Raj", what=what, person="Mia", when=START)
            await session.flush()
    await _join(admin, "mia")

    changes = (await _page(admin, "mia")).json()["recent_changes"]

    assert [change["what"] for change in changes] == ["Removed Mia from the blocked list", "Blocked Mia"]


async def test_only_the_newest_50_changes_are_listed(admin, engine):
    async with create_session_factory(engine)() as session, session.begin():
        for minute in range(51):
            add_audit_record(
                session, who="Raj", what="password changed", person="Raj", when=START + timedelta(minutes=minute)
            )
            await session.flush()

    changes = (await _page(admin, "Raj")).json()["recent_changes"]

    assert len(changes) == 50
    assert _time(changes[0]["when"]) == START + timedelta(minutes=50)
    assert _time(changes[-1]["when"]) == START + timedelta(minutes=1)


async def test_only_an_admin_gets_the_lists_and_a_page_and_a_changed_role_counts_at_once(admin):
    await _join(admin, "Mia")
    await _act(admin, "approve", "Mia")
    async with another_browser(admin) as mia:
        await mia.post("/api/login", json={"username": "Mia", "password": PASSWORD})
        for role, status in (("viewer", 403), ("admin", 200), ("viewer", 403)):
            if role != (await mia.get("/api/me")).json()["role"]:
                await _act(admin, "role", "Mia", role=role)
            answers = [await mia.get("/api/people"), await _page(mia, "Raj")]
            assert [answer.status_code for answer in answers] == [status, status]
            assert any("raj@example.com" in answer.text for answer in answers) == (role == "admin")


@pytest.mark.parametrize("username", ["a/b?c", "..", "a & b=#c"])
async def test_an_odd_username_has_a_page(admin, username):
    async with another_browser(admin) as browser:
        await sign_up(browser, username, "odd@example.com")

    page = (await _page(admin, username)).json()

    assert (page["username"], page["status"]) == (username, "waiting")


@pytest.mark.parametrize("username", ["Nobody", "raj"])  # exact, like the actions
async def test_a_username_nobody_has_is_not_found(admin, username):
    answer = await _page(admin, username)

    assert (answer.status_code, answer.json()) == (
        404, {"error": {"type": "not_found", "message": "Nobody has this username"}}
    )


async def test_the_audit_lists_all_seven_actions_with_who_what_and_both_values(admin):
    """Task 43's "Done when": each action through its address, then the Audit page's address."""
    await _join(admin, "Mia")
    await _join(admin, "Eve")
    await _act(admin, "approve", "Mia")
    await _act(admin, "reject", "Eve")
    await _act(admin, "unblock", "Eve")
    await _act(admin, "role", "Mia", role="admin")
    await _act(admin, "password", "Mia", password="another password")
    await _act(admin, "remove", "Mia")
    await _act(admin, "bring-back", "Mia")

    listed = (await admin.get("/api/audit")).json()

    assert listed["total"] == 7
    assert [(r["who"], r["kind"], r["what"], r["from"], r["to"]) for r in reversed(listed["records"])] == [
        ("Raj", "Person", "Approved Mia as Viewer", "waiting", "approved"),
        ("Raj", "Person", "Blocked Eve", "waiting", "rejected"),
        ("Raj", "Person", "Removed Eve from the blocked list", "rejected", "waiting"),
        ("Raj", "Person", "Mia's role", "viewer", "admin"),
        ("Raj", "Person", "Set a new password for Mia", None, None),
        ("Raj", "Person", "Removed Mia", "approved", "removed"),
        ("Raj", "Person", "Approved Mia again", "removed", "approved"),
    ]
