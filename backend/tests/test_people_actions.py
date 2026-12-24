"""Tasks 36 to 41: what an admin does to a person."""
import asyncio
from datetime import datetime

import pytest
from sqlalchemy import text

from tests.helpers import (
    AUDIT,
    PASSWORD,
    another_browser,
    at_once,
    audit_saves_slowly,
    refusal_of,
    running_gateway,
    set_person,
    sign_up,
    wait_for_blocked,
)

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
        await set_person(engine, "Tom", "role", "admin")
        await set_person(engine, "Tom", "status", "approved")
        yield browser


async def _act(browser, action, username="Mia", **extra):
    return await browser.post(f"/api/people/{action}", json={"username": username, **extra})


async def _log_in(browser, username="Mia", password=PASSWORD):
    return await browser.post("/api/login", json={"username": username, "password": password})


async def _records(engine):
    query = f"SELECT done_by, action, done_to, old_value, new_value, created_at FROM {AUDIT} ORDER BY id"
    async with engine.connect() as conn:
        return [tuple(row) for row in await conn.execute(text(query))]


async def _status(engine, username="Mia"):
    async with engine.connect() as conn:
        return await conn.scalar(text("SELECT status FROM dashboard_users WHERE username = :name"), {"name": username})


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
    assert await _records(engine) == [("Raj", "person_approved", "Mia", "waiting", "approved", now)]


async def test_of_two_admins_at_once_the_second_is_told(admin, tom, mia, engine):
    # Mia's row is held until both requests wait for it, so they really overlap.
    async with engine.connect() as gate, engine.connect() as watcher:
        await gate.execute(text("SELECT 1 FROM dashboard_users WHERE username = 'Mia' FOR UPDATE"))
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
    assert await _records(engine) == [("Raj", "person_rejected", "Mia", "waiting", "rejected", now)]


async def test_someone_who_is_not_waiting_cannot_be_rejected(admin, mia, engine):
    await _act(admin, "approve")
    answer = await _act(admin, "reject")
    assert (answer.status_code, answer.json()["error"]["type"]) == (409, "out_of_date")
    assert await _status(engine) == "approved"


# --- Task 38: remove from the blocked list ---


async def test_unblocked_person_waits_again_and_once_approved_logs_in_with_the_old_password(admin, mia):
    await _act(admin, "reject")
    assert (await _act(admin, "unblock")).status_code == 204
    assert (await _log_in(mia)).json()["error"]["type"] == "waiting"
    answer = await _act(admin, "approve")
    assert (answer.status_code, answer.json()) == (200, MIA | {"status": "approved"})
    assert (await _log_in(mia)).status_code == 200


async def test_a_login_from_before_the_rejection_does_not_work_again_after_the_unblock(admin, mia):
    await _act(admin, "reject")
    await _act(admin, "unblock")
    assert (await mia.get("/api/me")).status_code == 401


async def test_unblocked_person_who_signs_up_again_is_already_taken(admin, mia, engine):
    await _act(admin, "reject")
    await _act(admin, "unblock")
    answer = await sign_up(mia, "Mia", "mia@example.com")
    assert refusal_of(answer) == (409, "already_taken", "already taken")
    assert await _status(engine) == "waiting"


async def test_audit_records_the_unblock_and_keeps_the_rejection(admin, mia, engine):
    now = datetime.now().astimezone()
    admin.app.state.clock.now = lambda: now
    await _act(admin, "reject")
    await _act(admin, "unblock")
    assert await _records(engine) == [
        ("Raj", "person_rejected", "Mia", "waiting", "rejected", now),
        ("Raj", "person_unblocked", "Mia", "rejected", "waiting", now),
    ]


async def test_someone_who_is_not_blocked_cannot_be_unblocked(admin, mia, engine):
    await _act(admin, "approve")
    answer = await _act(admin, "unblock")
    assert (answer.status_code, answer.json()) == (
        409, {"error": {"type": "out_of_date", "message": "Mia isn't on the blocked list any more"}}
    )
    assert await _status(engine) == "approved"


# --- Task 39: change a role, and the last admin ---

LAST_ADMIN = {"error": {"type": "last_admin", "message": "there must always be at least one admin"}}


async def _roles(engine):
    async with engine.connect() as conn:
        return dict((await conn.execute(text("SELECT username, role FROM dashboard_users"))).all())


async def test_role_changes_both_ways_and_is_in_the_audit(admin, mia, engine):
    await _act(admin, "approve")
    now = datetime.now().astimezone()
    admin.app.state.clock.now = lambda: now
    for role in ("admin", "viewer"):
        answer = await _act(admin, "role", role=role)
        assert (answer.status_code, answer.json()) == (200, MIA | {"role": role, "status": "approved"})
        assert (await _roles(engine))["Mia"] == role
    assert (await _records(engine))[1:] == [
        ("Raj", "role_changed", "Mia", "viewer", "admin", now),
        ("Raj", "role_changed", "Mia", "admin", "viewer", now),
    ]


async def test_changed_role_counts_at_the_next_click(admin, mia):
    await _act(admin, "approve")
    async with another_browser(admin) as zoe:
        await sign_up(zoe, "Zoe", "zoe@example.com")
    await _act(admin, "role", role="admin")
    assert (await _act(mia, "approve", "Zoe")).status_code == 200
    await _act(admin, "role", role="viewer")
    assert (await _act(mia, "role", "Zoe", role="admin")).status_code == 403


# The two ways an admin can stop being one (tasks 39 and 40).
LOSING_AN_ADMIN = [("role", {"role": "viewer"}), ("remove", {})]


@pytest.mark.parametrize(("action", "extra"), LOSING_AN_ADMIN)
async def test_the_only_admin_cannot_become_a_viewer_or_be_removed(admin, mia, engine, action, extra):
    await _act(admin, "approve")
    answer = await _act(admin, action, "Raj", **extra)
    assert (answer.status_code, answer.json()) == (409, LAST_ADMIN)
    assert (await _roles(engine))["Raj"] == "admin"
    assert await _status(engine, "Raj") == "approved"
    assert (await admin.get("/api/me")).status_code == 200  # still logged in
    assert len(await _records(engine)) == 1  # only Mia's approval


@pytest.mark.parametrize("status", ["waiting", "removed"])
async def test_an_admin_who_is_not_approved_does_not_count(admin, tom, engine, status):
    await set_person(engine, "Tom", "status", status)
    answer = await _act(admin, "role", "Raj", role="viewer")
    assert (answer.status_code, answer.json()) == (409, LAST_ADMIN)
    assert (await _roles(engine))["Raj"] == "admin"


@pytest.mark.parametrize(("action", "extra"), LOSING_AN_ADMIN)
async def test_of_two_admins_demoting_or_removing_each_other_at_once_one_is_left(admin, tom, engine, action, extra):
    # Both rows are held until both requests wait, so neither can finish before the other has started.
    async with engine.connect() as gate, engine.connect() as watcher:
        await gate.execute(text("SELECT 1 FROM dashboard_users FOR UPDATE"))
        requests = [
            asyncio.create_task(_act(admin, action, "Tom", **extra)),
            asyncio.create_task(_act(tom, action, "Raj", **extra)),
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


async def test_two_admins_who_set_each_others_password_at_once_do_not_wait_for_each_other_forever(admin, tom, engine):
    # Each has the other's row locked when their record is saved, which points at both of them.
    async with audit_saves_slowly(engine):
        answers = await at_once(
            engine,
            "SELECT 1 FROM dashboard_users FOR UPDATE",
            _act(admin, "password", "Tom", password=NEW_PASSWORD),
            _act(tom, "password", "Raj", password=NEW_PASSWORD),
        )
    assert [answer.status_code for answer in answers] == [204, 204]


@pytest.mark.parametrize(
    ("action", "extra", "change_status"), [("password", {"password": NEW_PASSWORD}, 204), ("remove", {}, 200)]
)
@pytest.mark.parametrize(("login_first", "login_status"), [(True, 200), (False, 401)])
async def test_login_does_not_survive_a_new_password_or_a_removal_at_the_same_time(
    admin, mia, engine, login_first, login_status, action, extra, change_status
):
    await _act(admin, "approve")
    async with another_browser(admin) as second, engine.connect() as gate, engine.connect() as watcher:
        await gate.execute(text("SELECT 1 FROM dashboard_users WHERE username = 'Mia' FOR UPDATE"))
        login, change = _log_in(second), _act(admin, action, **extra)
        # Whoever waits first for Mia's row also gets it first.
        requests = []
        for request in (login, change) if login_first else (change, login):
            requests.append(asyncio.create_task(request))
            await wait_for_blocked(watcher, requests)
        await gate.rollback()
        async with asyncio.timeout(10):
            answers = await asyncio.gather(*requests)
        assert sorted(answer.status_code for answer in answers) == sorted([login_status, change_status])
        assert (await second.get("/api/me")).status_code == 401
    async with engine.connect() as conn:
        mias_logins = (
            "SELECT count(*) FROM logins JOIN dashboard_users u ON u.id = dashboard_user_id WHERE username = 'Mia'"
        )
        assert await conn.scalar(text(mias_logins)) == 0


async def test_audit_says_the_password_was_changed_but_not_to_what(admin, mia, engine):
    await _act(admin, "approve")
    now = datetime.now().astimezone()
    admin.app.state.clock.now = lambda: now
    await _act(admin, "password", password=NEW_PASSWORD)
    async with engine.connect() as conn:
        record = (await conn.execute(text("SELECT * FROM audit_records ORDER BY id DESC LIMIT 1"))).one()
    assert (await _records(engine))[-1] == ("Raj", "password_changed", "Mia", None, None, now)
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


# --- Task 40: remove a person, and bring them back ---


async def test_removed_person_is_logged_out_on_every_browser(admin, mia):
    await _act(admin, "approve")
    async with another_browser(admin) as second:
        await _log_in(second)
        answer = await _act(admin, "remove")
        assert (answer.status_code, answer.json()) == (200, MIA | {"status": "removed"})
        answers = [await browser.get("/api/me") for browser in (mia, second, admin)]
        assert [answer.status_code for answer in answers] == [401, 401, 200]
        # Ended, not only refused: bringing her back doesn't revive an old login.
        await _act(admin, "bring-back")
        assert [(await browser.get("/api/me")).status_code for browser in (mia, second)] == [401, 401]


async def test_removed_person_is_told_wrong_username_or_password(admin, mia):
    await _act(admin, "approve")
    await _act(admin, "remove")
    answer = await _log_in(mia)
    assert (answer.status_code, answer.json()["error"]["message"]) == (401, "wrong username or password")


@pytest.mark.parametrize(("username", "email"), [("mIA", "new@example.com"), ("New", "MIA@Example.com")])
async def test_removed_username_and_email_stay_taken(admin, mia, username, email):
    await _act(admin, "approve")
    await _act(admin, "remove")
    answer = await sign_up(mia, username, email)
    assert (answer.status_code, answer.json()) == (
        409, {"error": {"type": "already_taken", "message": "already taken"}}
    )


@pytest.mark.parametrize("role_before", ["viewer", "admin"])
async def test_brought_back_person_logs_in_as_a_viewer(admin, mia, engine, role_before):
    await _act(admin, "approve")
    await set_person(engine, "Mia", "role", role_before)
    await _act(admin, "remove")
    answer = await _act(admin, "bring-back")
    assert (answer.status_code, answer.json()) == (200, MIA | {"status": "approved"})
    assert (await _log_in(mia)).status_code == 200
    assert (await mia.get("/api/me")).json()["role"] == "viewer"


async def test_audit_records_the_removal_and_the_return(admin, mia, engine):
    await _act(admin, "approve")
    now = datetime.now().astimezone()
    admin.app.state.clock.now = lambda: now
    await _act(admin, "remove")
    await _act(admin, "bring-back")
    assert (await _records(engine))[1:] == [
        ("Raj", "person_removed", "Mia", "approved", "removed", now),
        ("Raj", "person_brought_back", "Mia", "removed", "approved", now),
    ]


async def test_audit_keeps_the_name_of_an_admin_who_is_removed(admin, tom, mia, engine):
    await _act(tom, "approve")
    await _act(admin, "remove", "Tom")
    assert [record[:3] for record in await _records(engine)] == [
        ("Tom", "person_approved", "Mia"),
        ("Raj", "person_removed", "Tom"),
    ]


@pytest.mark.parametrize(
    ("action", "status", "message"),
    [
        ("remove", "waiting", "Mia isn't approved"),
        ("remove", "rejected", "Mia isn't approved"),
        ("remove", "removed", "Mia isn't approved"),
        ("bring-back", "waiting", "Mia isn't removed"),
        ("bring-back", "approved", "Mia isn't removed"),
        ("bring-back", "rejected", "Mia isn't removed"),
    ],
)
async def test_remove_or_bring_back_in_the_wrong_status_is_out_of_date(admin, mia, engine, action, status, message):
    await set_person(engine, "Mia", "status", status)
    answer = await _act(admin, action)
    assert (answer.status_code, answer.json()) == (409, {"error": {"type": "out_of_date", "message": message}})
    assert await _status(engine) == status
    assert await _records(engine) == []


# --- Tasks 36 to 41: only an admin ---


@pytest.mark.parametrize(
    ("action", "status", "extra"),  # the status in which the action would work for an admin
    [
        ("approve", "waiting", {}),
        ("reject", "waiting", {}),
        ("unblock", "rejected", {}),
        ("role", "approved", {"role": "admin"}),
        ("password", "approved", {"password": NEW_PASSWORD}),
        ("remove", "approved", {}),
        ("bring-back", "removed", {}),
    ],
)
async def test_a_viewer_cannot_act_on_a_person(admin, mia, engine, action, status, extra):
    async with another_browser(admin) as tom:
        await sign_up(tom, "Tom", "tom@example.com")
    await set_person(engine, "Tom", "status", status)
    await set_person(engine, "Mia", "status", "approved")

    async def toms_row():
        async with engine.connect() as conn:
            query = "SELECT role, status, password_hash FROM dashboard_users WHERE username = 'Tom'"
            return (await conn.execute(text(query))).one()

    before = await toms_row()
    answer = await _act(mia, action, "Tom", **extra)
    assert (answer.status_code, answer.json()["error"]["type"]) == (403, "not_allowed")
    assert await toms_row() == before
    assert await _records(engine) == []
