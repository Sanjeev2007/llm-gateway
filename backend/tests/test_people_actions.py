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


async def _act(browser, action, username="Mia"):
    return await browser.post(f"/api/people/{action}", json={"username": username})


async def _log_in(browser, username="Mia"):
    return await browser.post("/api/login", json={"username": username, "password": PASSWORD})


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


async def test_of_two_admins_at_once_the_second_is_told(admin, mia, engine):
    async with another_browser(admin) as tom:
        await sign_up(tom, "Tom", "tom@example.com")
        async with engine.begin() as conn:
            await conn.execute(text("UPDATE people SET role = 'admin', status = 'approved' WHERE username = 'Tom'"))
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
