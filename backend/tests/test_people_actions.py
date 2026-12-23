"""Tasks 36 to 41: what an admin does to a person."""
import asyncio
from datetime import datetime

import pytest
from sqlalchemy import text

from tests.helpers import PASSWORD, another_browser, running_gateway, sign_up, wait_for_blocked

MIA = {"username": "Mia", "email": "mia@example.com", "role": "viewer"}


@pytest.fixture
async def admin(engine):
    """Raj's browser. He signed up first, so he's the admin."""
    async with running_gateway() as running:
        await sign_up(running)
        yield running


@pytest.fixture
async def mia(admin):
    """Mia's browser. She has signed up and is waiting."""
    async with another_browser(admin) as browser:
        await sign_up(browser, "Mia", "mia@example.com")
        yield browser


@pytest.fixture
async def tom(admin, engine):
    """Tom's browser. He's a second admin."""
    async with another_browser(admin) as browser:
        await sign_up(browser, "Tom", "tom@example.com")
        async with engine.begin() as conn:
            await conn.execute(text("UPDATE people SET role = 'admin', status = 'approved' WHERE username = 'Tom'"))
        yield browser


async def _act(browser, action, username="Mia", **extra):
    return await browser.post(f"/api/people/{action}", json={"username": username, **extra})


async def _log_in(browser, username="Mia", password=PASSWORD):
    return await browser.post("/api/login", json={"username": username, "password": password})


async def _records(engine):
    query = 'SELECT who, what, person, "from", "to", "when" FROM audit_records ORDER BY id'
    async with engine.connect() as conn:
        return [tuple(row) for row in await conn.execute(text(query))]


async def _status(engine, username="Mia"):
    async with engine.connect() as conn:
        return await conn.scalar(text("SELECT status FROM people WHERE username = :name"), {"name": username})


# --- Task 36: approve ---


async def test_approved_person_logs_in_and_sees_the_dashboard_as_a_viewer(admin, mia):
    answer = await _act(admin, "approve")
    assert (answer.status_code, answer.json()) == (200, MIA | {"status": "approved"})
    assert (await _log_in(mia)).status_code == 200
    me = (await mia.get("/api/me")).json()
    assert (me["role"], me["status"]) == ("viewer", "approved")


async def test_audit_says_who_approved_whom_and_when(admin, mia, engine):
    now = datetime.now().astimezone()
    admin.app.state.clock.now = lambda: now
    await _act(admin, "approve")
    assert await _records(engine) == [("Raj", "person approved", "Mia", "waiting", "approved", now)]


async def test_a_viewer_cannot_approve(admin, mia, engine):
    await _act(admin, "approve")
    async with another_browser(admin) as tom:
        await sign_up(tom, "Tom", "tom@example.com")
    answer = await _act(mia, "approve", "Tom")
    assert (answer.status_code, answer.json()["error"]["type"]) == (403, "not_allowed")
    assert await _status(engine, "Tom") == "waiting"


async def test_of_two_admins_at_once_the_second_is_told(admin, tom, mia, engine):
    # Mia's row is held until both requests wait for it, so they really overlap.
    async with engine.connect() as gate, engine.connect() as watcher:
        await gate.execute(text("SELECT 1 FROM people WHERE username = 'Mia' FOR UPDATE"))
        requests = [asyncio.create_task(_act(browser, "approve")) for browser in (admin, tom)]
        await wait_for_blocked(watcher, requests)
        await gate.rollback()
        answers = await asyncio.gather(*requests)
    first, second = sorted(answers, key=lambda answer: answer.status_code)
    assert first.status_code == 200
    assert (second.status_code, second.json()) == (
        409, {"error": {"type": "out_of_date", "message": "Mia isn't waiting any more"}}
    )
    assert len(await _records(engine)) == 1


async def test_someone_who_is_not_waiting_cannot_be_approved(admin, engine):
    answer = await _act(admin, "approve", "Raj")
    assert (answer.status_code, answer.json()["error"]["type"]) == (409, "out_of_date")
    assert await _records(engine) == []


@pytest.mark.parametrize("username", ["Nobody", "mia"])  # the dashboard sends the username as it is stored
async def test_approving_a_username_nobody_has_is_not_found(admin, mia, engine, username):
    answer = await _act(admin, "approve", username)
    assert (answer.status_code, answer.json()) == (
        404, {"error": {"type": "not_found", "message": "Nobody has this username"}}
    )
    assert await _status(engine) == "waiting"


# --- Task 37: reject, and the blocked list ---

BLOCKED = {"error": {"type": "blocked", "message": "This username or email is blocked"}}


async def test_rejected_person_is_told_wrong_username_or_password(admin, mia):
    answer = await _act(admin, "reject")
    assert (answer.status_code, answer.json()) == (200, MIA | {"status": "rejected"})
    answer = await _log_in(mia)
    assert (answer.status_code, answer.json()["error"]["message"]) == (401, "wrong username or password")


async def test_someone_rejected_while_waiting_is_logged_out(admin, mia):
    await _act(admin, "reject")
    answer = await mia.get("/api/me")
    assert (answer.status_code, answer.json()["error"]["message"]) == (401, "You've been logged out")


@pytest.mark.parametrize(
    ("username", "email"),
    [("mIA", "new@example.com"), ("New", "MIA@Example.com"), ("Mia", "mia@example.com"),
     # One is the blocked person's, the other a normal person's.
     ("Raj", "mia@example.com"), ("Mia", "raj@example.com")],
)
async def test_rejected_username_or_email_cannot_sign_up_again(admin, mia, username, email):
    await _act(admin, "reject")
    answer = await sign_up(mia, username, email)
    assert (answer.status_code, answer.json()) == (409, BLOCKED)


async def test_blocked_email_with_an_invisible_character_is_a_bad_request(admin, mia):
    await _act(admin, "reject")
    answer = await sign_up(mia, "New", "mia@example.com\u200b")
    assert (answer.status_code, answer.json()["error"]["message"]) == (400, "email: can't contain invisible characters")


async def test_audit_records_the_rejection(admin, mia, engine):
    now = datetime.now().astimezone()
    admin.app.state.clock.now = lambda: now
    await _act(admin, "reject")
    assert await _records(engine) == [("Raj", "person rejected", "Mia", "waiting", "rejected", now)]


async def test_someone_who_is_not_waiting_cannot_be_rejected(admin, mia, engine):
    await _act(admin, "approve")
    answer = await _act(admin, "reject")
    assert (answer.status_code, answer.json()["error"]["type"]) == (409, "out_of_date")
    assert await _status(engine) == "approved"


async def test_a_viewer_cannot_reject(admin, mia, engine):
    await _act(admin, "approve")
    async with another_browser(admin) as tom:
        await sign_up(tom, "Tom", "tom@example.com")
    assert (await _act(mia, "reject", "Tom")).status_code == 403
    assert await _status(engine, "Tom") == "waiting"


# --- Task 38: remove from the blocked list ---


async def test_unblocked_person_who_was_logged_in_while_waiting_can_sign_up_again(admin, mia, engine):
    await _act(admin, "reject")
    assert (await _act(admin, "unblock")).status_code == 204
    answer = await sign_up(mia, "Mia", "mia@example.com")
    assert answer.status_code == 200
    assert await _status(engine) == "waiting"


async def test_audit_records_the_unblock_and_keeps_the_rejection(admin, mia, engine):
    now = datetime.now().astimezone()
    admin.app.state.clock.now = lambda: now
    await _act(admin, "reject")
    await _act(admin, "unblock")
    assert await _records(engine) == [
        ("Raj", "person rejected", "Mia", "waiting", "rejected", now),
        ("Raj", "person unblocked", "Mia", "rejected", None, now),
    ]


async def test_someone_who_is_not_blocked_cannot_be_unblocked(admin, mia, engine):
    await _act(admin, "approve")
    answer = await _act(admin, "unblock")
    assert (answer.status_code, answer.json()) == (
        409, {"error": {"type": "out_of_date", "message": "Mia isn't on the blocked list any more"}}
    )
    assert await _status(engine) == "approved"


async def test_a_viewer_cannot_unblock(admin, mia, engine):
    await _act(admin, "approve")
    async with another_browser(admin) as tom:
        await sign_up(tom, "Tom", "tom@example.com")
    await _act(admin, "reject", "Tom")
    assert (await _act(mia, "unblock", "Tom")).status_code == 403
    assert await _status(engine, "Tom") == "rejected"


# --- Task 39: change a role, and the last admin ---

LAST_ADMIN = {"error": {"type": "last_admin", "message": "there must always be at least one admin"}}


async def _roles(engine):
    async with engine.connect() as conn:
        return dict((await conn.execute(text("SELECT username, role FROM people"))).all())


async def test_role_changes_both_ways_and_is_in_the_audit(admin, mia, engine):
    await _act(admin, "approve")
    now = datetime.now().astimezone()
    admin.app.state.clock.now = lambda: now
    for role in ("admin", "viewer"):
        answer = await _act(admin, "role", role=role)
        assert (answer.status_code, answer.json()) == (200, MIA | {"role": role, "status": "approved"})
        assert (await _roles(engine))["Mia"] == role
    assert (await _records(engine))[1:] == [
        ("Raj", "role changed", "Mia", "viewer", "admin", now),
        ("Raj", "role changed", "Mia", "admin", "viewer", now),
    ]


async def test_changed_role_counts_at_the_next_click(admin, mia):
    await _act(admin, "approve")
    async with another_browser(admin) as zoe:
        await sign_up(zoe, "Zoe", "zoe@example.com")
    await _act(admin, "role", role="admin")
    assert (await _act(mia, "approve", "Zoe")).status_code == 200
    await _act(admin, "role", role="viewer")
    assert (await _act(mia, "role", "Zoe", role="admin")).status_code == 403


async def test_the_only_admin_cannot_become_a_viewer(admin, mia, engine):
    await _act(admin, "approve")
    answer = await _act(admin, "role", "Raj", role="viewer")
    assert (answer.status_code, answer.json()) == (409, LAST_ADMIN)
    assert (await _roles(engine))["Raj"] == "admin"
    assert len(await _records(engine)) == 1  # only Mia's approval


@pytest.mark.parametrize("status", ["waiting", "removed"])
async def test_an_admin_who_is_not_approved_does_not_count(admin, tom, engine, status):
    async with engine.begin() as conn:
        await conn.execute(text("UPDATE people SET status = :status WHERE username = 'Tom'"), {"status": status})
    answer = await _act(admin, "role", "Raj", role="viewer")
    assert (answer.status_code, answer.json()) == (409, LAST_ADMIN)
    assert (await _roles(engine))["Raj"] == "admin"


async def test_of_two_admins_demoting_each_other_at_once_one_is_left(admin, tom, engine):
    # Both rows are held until both requests wait, so neither can finish before the other has started.
    async with engine.connect() as gate, engine.connect() as watcher:
        await gate.execute(text("SELECT 1 FROM people FOR UPDATE"))
        requests = [
            asyncio.create_task(_act(admin, "role", "Tom", role="viewer")),
            asyncio.create_task(_act(tom, "role", "Raj", role="viewer")),
        ]
        await wait_for_blocked(watcher, requests)
        await gate.rollback()
        async with asyncio.timeout(10):
            answers = await asyncio.gather(*requests)
    first, second = sorted(answers, key=lambda answer: answer.status_code)
    assert first.status_code == 200
    assert (second.status_code, second.json()) == (409, LAST_ADMIN)
    assert sorted((await _roles(engine)).values()) == ["admin", "viewer"]
    assert len(await _records(engine)) == 1


async def test_the_role_someone_already_has_is_out_of_date(admin, tom, mia, engine):
    await _act(admin, "approve")
    for username, role, message in (("Mia", "viewer", "Mia is already a viewer"), ("Tom", "admin", "Tom is already an admin")):
        answer = await _act(admin, "role", username, role=role)
        assert (answer.status_code, answer.json()) == (409, {"error": {"type": "out_of_date", "message": message}})
    assert len(await _records(engine)) == 1  # only Mia's approval


async def test_role_of_someone_who_is_not_approved_cannot_change(admin, mia, engine):
    answer = await _act(admin, "role", role="admin")
    assert (answer.status_code, answer.json()) == (
        409, {"error": {"type": "out_of_date", "message": "Mia isn't approved"}}
    )
    assert (await _roles(engine))["Mia"] == "viewer"


async def test_role_of_a_username_nobody_has_is_not_found(admin):
    answer = await _act(admin, "role", "Nobody", role="admin")
    assert (answer.status_code, answer.json()["error"]["type"]) == (404, "not_found")


async def test_a_role_that_does_not_exist_is_a_bad_request(admin, mia):
    await _act(admin, "approve")
    answer = await _act(admin, "role", role="owner")
    assert (answer.status_code, answer.json()["error"]["type"]) == (400, "bad_request")


async def test_a_viewer_cannot_change_a_role(admin, mia, engine):
    await _act(admin, "approve")
    assert (await _act(mia, "role", role="admin")).status_code == 403
    assert (await _roles(engine))["Mia"] == "viewer"


# --- Task 41: an admin sets a new password ---

NEW_PASSWORD = "battery staple"


async def test_new_password_works_and_the_old_one_fails(admin, mia):
    await _act(admin, "approve")
    answer = await _act(admin, "password", password=NEW_PASSWORD)
    assert (answer.status_code, answer.content) == (204, b"")
    old = await _log_in(mia)
    assert (old.status_code, old.json()["error"]["type"]) == (401, "wrong_details")
    assert (await _log_in(mia, password=NEW_PASSWORD)).status_code == 200


async def test_new_password_ends_all_their_logins_and_nobody_elses(admin, mia):
    await _act(admin, "approve")
    async with another_browser(admin) as second:
        await _log_in(second)
        await _act(admin, "password", password=NEW_PASSWORD)
        answers = [await browser.get("/api/me") for browser in (mia, second, admin)]
    assert [answer.status_code for answer in answers] == [401, 401, 200]


@pytest.mark.parametrize(("login_first", "login_status"), [(True, 200), (False, 401)])
async def test_login_with_the_old_password_does_not_survive_a_change_at_the_same_time(
    admin, mia, engine, login_first, login_status
):
    await _act(admin, "approve")
    async with another_browser(admin) as second, engine.connect() as gate, engine.connect() as watcher:
        await gate.execute(text("SELECT 1 FROM people WHERE username = 'Mia' FOR UPDATE"))
        login, change = _log_in(second), _act(admin, "password", password=NEW_PASSWORD)
        # Whoever waits first for Mia's row also gets it first.
        requests = []
        for request in (login, change) if login_first else (change, login):
            requests.append(asyncio.create_task(request))
            await wait_for_blocked(watcher, requests)
        await gate.rollback()
        async with asyncio.timeout(10):
            answers = await asyncio.gather(*requests)
        assert sorted(answer.status_code for answer in answers) == sorted([login_status, 204])
        assert (await second.get("/api/me")).status_code == 401


async def test_audit_says_the_password_was_changed_but_not_to_what(admin, mia, engine):
    await _act(admin, "approve")
    now = datetime.now().astimezone()
    admin.app.state.clock.now = lambda: now
    await _act(admin, "password", password=NEW_PASSWORD)
    async with engine.connect() as conn:
        record = (await conn.execute(text("SELECT * FROM audit_records ORDER BY id DESC LIMIT 1"))).one()
    assert (await _records(engine))[-1] == ("Raj", "password changed", "Mia", None, None, now)
    assert NEW_PASSWORD not in str(record)
    assert "$argon2" not in str(record)


async def test_too_short_a_password_is_refused_and_changes_nothing(admin, mia, engine):
    await _act(admin, "approve")
    answer = await _act(admin, "password", password="s3cret7")
    assert (answer.status_code, answer.json()["error"]["type"]) == (400, "bad_request")
    assert "s3cret7" not in answer.text
    assert (await mia.get("/api/me")).status_code == 200  # still logged in
    assert (await _log_in(mia)).status_code == 200
    assert len(await _records(engine)) == 1  # only Mia's approval


async def test_someone_who_is_not_approved_gets_no_new_password(admin, mia, engine):
    answer = await _act(admin, "password", password=NEW_PASSWORD)
    assert (answer.status_code, answer.json()) == (
        409, {"error": {"type": "out_of_date", "message": "Mia isn't approved"}}
    )
    assert (await _log_in(mia)).json()["error"]["type"] == "waiting"  # so the old password is still right
    assert await _records(engine) == []


async def test_a_viewer_cannot_set_a_password(admin, mia):
    await _act(admin, "approve")
    assert (await _act(mia, "password", "Raj", password=NEW_PASSWORD)).status_code == 403
    async with another_browser(admin) as second:
        assert (await _log_in(second, "Raj")).status_code == 200
