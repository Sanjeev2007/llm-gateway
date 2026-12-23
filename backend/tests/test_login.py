"""Task 29: the Logins table, logging in and "who am I"."""
import asyncio
from http.cookies import SimpleCookie
import json
import time

import httpx
import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from tests.helpers import PASSWORD, running_gateway, sign_up

RAJ = {"username": "Raj", "role": "admin", "status": "approved"}
MIA = {"username": "Mia", "role": "viewer", "status": "waiting"}
WRONG_DETAILS = {"error": {"type": "wrong_details", "message": "wrong username or password"}}
LOGGED_OUT = {"error": {"type": "logged_out", "message": "You've been logged out"}}


@pytest.fixture
async def client(engine):
    """A browser in which nobody is logged in. Raj, the admin, has an account."""
    async with running_gateway() as running:
        await sign_up(running)
        running.cookies.clear()
        yield running


def _another_browser(client):
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=client.app), base_url="http://test")


async def _log_in(client, username="Raj", password=PASSWORD):
    # json.dumps, because httpx's own json= can't send half a character ("\ud800").
    body = json.dumps({"username": username, "password": password})
    return await client.post("/api/login", content=body, headers={"Content-Type": "application/json"})


async def _count_logins(engine):
    async with engine.connect() as conn:
        return await conn.scalar(text("SELECT count(*) FROM logins"))


async def _set_status(conn, status):
    await conn.execute(text("UPDATE people SET status = :status WHERE username = 'Raj'"), {"status": status})


async def test_right_details_log_in(client):
    answer = await _log_in(client)
    assert (answer.status_code, answer.json()) == (200, RAJ)
    me = await client.get("/api/me")
    assert (me.status_code, me.json()) == (200, RAJ | {"company_name": "Veridian Insights"})


async def test_logged_in_on_two_browsers_both_work(client):
    async with _another_browser(client) as other:
        await _log_in(client)
        await _log_in(other)
        assert client.cookies["login"] != other.cookies["login"]
        assert [(await browser.get("/api/me")).status_code for browser in (client, other)] == [200, 200]


@pytest.mark.parametrize("username", ["rAJ", "  raj "])
async def test_capitals_and_outer_spaces_in_the_username_do_not_count(client, username):
    assert (await _log_in(client, username)).json() == RAJ


async def test_two_ways_of_writing_one_letter_are_one_username(client):
    await sign_up(client, "\u00c9va", "eva@example.com")  # É as one character
    answer = await _log_in(client, "e\u0301va")  # e and an accent
    assert answer.json()["error"]["type"] == "waiting"  # so she was found


@pytest.mark.parametrize(
    ("username", "password"),
    [
        ("Raj", "wrong password"), ("Raj", PASSWORD.upper()), ("Raj", ""), ("Raj", "\ud800"), ("Nobody", PASSWORD),
        # Usernames that nobody can have signed up with.
        ("", PASSWORD), ("  ", PASSWORD), ("raj\u200b", PASSWORD), ("ra\x00j", PASSWORD), ("\ud800", PASSWORD),
        ("r" * 255, PASSWORD),
    ],
)
async def test_wrong_username_and_wrong_password_get_the_same_answer(client, engine, username, password):
    before = await _count_logins(engine)
    answer = await _log_in(client, username, password)
    assert (answer.status_code, answer.json()) == (401, WRONG_DETAILS)
    assert "set-cookie" not in answer.headers
    assert await _count_logins(engine) == before


@pytest.mark.parametrize("status", ["rejected", "removed"])
async def test_rejected_or_removed_person_gets_the_same_answer_as_a_wrong_password(client, engine, status):
    async with engine.begin() as conn:
        await _set_status(conn, status)
    answer = await _log_in(client)
    assert (answer.status_code, answer.json()) == (401, WRONG_DETAILS)
    assert "set-cookie" not in answer.headers


async def test_unknown_username_takes_as_long_as_a_wrong_password(client):
    async def fastest(username):
        times = []
        for _ in range(5):
            start = time.perf_counter()
            await _log_in(client, username, "wrong password")
            times.append(time.perf_counter() - start)
        return min(times)

    # Without the password check an unknown username is answered many times faster.
    assert await fastest("Nobody") > 0.5 * await fastest("Raj")


async def test_waiting_person_is_told_so_only_with_the_right_password(client):
    await sign_up(client, "Mia", "mia@example.com")
    client.cookies.clear()
    answer = await _log_in(client, "Mia")
    assert answer.status_code == 403
    assert answer.json() == {"error": {"type": "waiting", "message": "Your account is still waiting for approval"}}
    assert "set-cookie" not in answer.headers
    assert (await _log_in(client, "Mia", "wrong password")).json() == WRONG_DETAILS


@pytest.mark.parametrize("body", [{"username": "Raj"}, {"password": PASSWORD}, {"username": "Raj", "password": None}])
async def test_missing_field_is_a_bad_request(client, body):
    answer = await client.post("/api/login", json=body)
    assert (answer.status_code, answer.json()["error"]["type"]) == (400, "bad_request")
    assert PASSWORD not in answer.text


async def test_person_removed_during_the_password_check_is_not_logged_in(client, engine):
    before = await _count_logins(engine)
    async with engine.connect() as admin, engine.connect() as watcher:
        await _set_status(admin, "removed")  # not saved yet, so the login still finds them approved
        login = asyncio.create_task(_log_in(client))
        waiting = text(
            "SELECT count(*) FROM pg_stat_activity WHERE datname = current_database() AND wait_event_type = 'Lock'"
        )
        async with asyncio.timeout(10):
            while not login.done() and await watcher.scalar(waiting) == 0:
                await watcher.rollback()  # the list of waiting connections is fixed per transaction
                await asyncio.sleep(0.01)
        await admin.commit()
        answer = await login
    assert (answer.status_code, answer.json()) == (401, WRONG_DETAILS)
    assert await _count_logins(engine) == before


async def test_signing_up_logs_in_also_while_waiting(client):
    await sign_up(client, "Mia", "mia@example.com")
    me = await client.get("/api/me")
    assert (me.status_code, me.json()) == (200, MIA | {"company_name": "Veridian Insights"})


async def test_sign_up_whose_login_cannot_be_saved_leaves_no_person(client, engine, monkeypatch):
    monkeypatch.setattr("app.logins.secrets.token_urlsafe", lambda: "same id")
    await _log_in(client)
    with pytest.raises(IntegrityError):
        await sign_up(client, "Mia", "mia@example.com")
    async with engine.connect() as conn:
        assert (await conn.scalars(text("SELECT username FROM people"))).all() == ["Raj"]


async def test_who_am_i_without_a_cookie_is_not_logged_in(client):
    answer = await client.get("/api/me")
    assert (answer.status_code, answer.json()["error"]["type"]) == (401, "not_logged_in")


@pytest.mark.parametrize("cookie", ["made-up", "", r'"\000"'])  # the last one is read as a zero byte
async def test_cookie_of_a_login_that_does_not_exist_is_logged_out(client, cookie):
    answer = await client.get("/api/me", headers={"Cookie": f"login={cookie}"})
    assert (answer.status_code, answer.json()) == (401, LOGGED_OUT)


async def test_cookie_is_hidden_from_the_page_and_outlives_a_closed_browser(client):
    answer = await _log_in(client)
    cookie = SimpleCookie(answer.headers["set-cookie"])["login"]
    assert (cookie["httponly"], cookie["samesite"], cookie["path"]) == (True, "strict", "/")
    assert not cookie["secure"]  # the dashboard runs on http://localhost
    assert int(cookie["max-age"]) > 24 * 60 * 60
    assert cookie.value not in answer.text
