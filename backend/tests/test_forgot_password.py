"""Task 113: someone who forgot their password sets a new one themselves, by email."""
import asyncio
from collections import Counter
from datetime import timedelta
import http.client
import json
import re

import pytest

from app.core import passwords
from app.core.key_lock import derived_secret
from app.core.tries_count import TriesCount
from app.services import password_links
from tests.helpers import (
    AUDIT,
    PASSWORD,
    StandInGmail,
    StoppedClock,
    another_browser,
    at_once,
    local,
    log_in,
    make_settings,
    query_rows,
    refusal_of,
    run_sql,
    running_gateway,
    set_person,
    sign_up,
    sign_up_viewer,
    started_gateway,
    wait_for_blocked,
)

NEW_PASSWORD = "battery staple"
NO_LONGER_WORKS = (409, "out_of_date", "This link no longer works. Ask for a new one.")
WRONG = (401, "wrong_details", "wrong username or password")
LINK = re.compile(r"https://gateway\.example\.com/new-password#(\S+)")


def _too_many(wait):
    return 429, "too_many_tries", f"Too many tries. Try again in {wait}."


@pytest.fixture
def gmail(monkeypatch):
    return StandInGmail(monkeypatch)


@pytest.fixture
async def client(engine, key_secret, gmail):
    """A browser in which nobody is logged in. Raj is the admin, Mia a viewer. No email was sent yet."""
    async with running_gateway(make_settings(dashboard_url="https://gateway.example.com")) as running:
        running.app.state.clock = StoppedClock(local(2026, 12, 27, 12))
        await sign_up(running)
        await sign_up_viewer(running, engine)
        await running.app.state.emails.finish()
        running.cookies.clear()
        gmail.sent.clear()
        yield running


async def _forgot(browser, email="mia@example.com"):
    answer = await browser.post("/api/forgot-password", json={"email": email})
    await browser.app.state.emails.finish()
    return answer


async def _token(browser, gmail, email="mia@example.com"):
    """Ask for a link, and take its secret part from the email."""
    await _forgot(browser, email)
    return LINK.search(gmail.sent[-1][1].get_content())[1]


async def _set_new(browser, token, password=NEW_PASSWORD):
    return await browser.post("/api/new-password", json={"token": token, "password": password})


async def _still_has_the_old_password(browser, username="Mia"):
    return (await log_in(browser, username)).status_code == 200


# --- The email ---


async def test_the_email_goes_to_that_person_only_with_a_link_from_the_settings(client, gmail):
    client.headers["Host"] = "evil.example.net"
    client.headers["Origin"] = "https://evil.example.net"
    assert (await _forgot(client)).status_code == 204

    [(to, message)] = gmail.sent
    assert to == ["mia@example.com"]
    assert message["Subject"] == "Set a new password"
    assert "for Mia" in message.get_content()  # logging in needs the username
    assert LINK.search(message.get_content())
    assert "evil" not in message.as_string()


async def test_it_goes_to_the_address_they_signed_up_with_not_to_the_one_typed(client, gmail):
    await _forgot(client, " MIA@Example.com ")
    assert [to for to, _ in gmail.sent] == [["mia@example.com"]]


async def test_a_waiting_persons_username_is_not_mailed(client, gmail):
    """Anyone can sign up with another person's email, and with a username that is a message to them."""
    await sign_up(client, "you: open https://evil.example.net", "victim@example.com")
    await client.app.state.emails.finish()
    await _forgot(client, "victim@example.com")

    to, message = gmail.sent[-1]
    assert to == ["victim@example.com"]
    assert "evil" not in message.as_string()
    assert "for your account" in message.get_content()


async def test_an_email_without_an_account_gets_the_same_answer_and_no_email(client, gmail):
    known, unknown = await _forgot(client), await _forgot(client, "nobody@example.com")
    assert (known.status_code, known.content) == (unknown.status_code, unknown.content)
    assert known.headers == unknown.headers
    assert len(gmail.sent) == 1


async def test_the_answer_does_not_wait_for_looking_the_email_up(client, engine, gmail):
    async with engine.connect() as gate:
        await gate.exec_driver_sql("LOCK TABLE dashboard_users IN ACCESS EXCLUSIVE MODE")
        async with asyncio.timeout(5):
            answer = await client.post("/api/forgot-password", json={"email": "mia@example.com"})
        assert answer.status_code == 204
        await gate.rollback()
    await client.app.state.emails.finish()
    assert len(gmail.sent) == 1


@pytest.mark.parametrize(("status", "emails"), [("waiting", 1), ("rejected", 0), ("removed", 0)])
async def test_only_approved_and_waiting_people_get_one(client, engine, gmail, status, emails):
    await set_person(engine, "Mia", "status", status)
    assert (await _forgot(client)).status_code == 204
    assert len(gmail.sent) == emails


async def test_something_that_is_no_email_is_refused(client):
    assert refusal_of(await _forgot(client, "mia")) == (
        400, "bad_request", "email: must look like name@company.com",
    )


@pytest.fixture
async def elsewhere(client):
    async with another_browser(client, "10.0.0.2") as browser:
        browser.app = client.app
        yield browser


async def test_the_fourth_within_15_minutes_for_one_email_gets_the_same_answer_and_no_email(client, elsewhere, gmail):
    seconds = [1000.0]
    client.app.state.password_emails = TriesCount(3, 15 * 60, clock=lambda: seconds[0])
    for browser, email in ((client, "mia@example.com"), (client, "MIA@example.com"), (elsewhere, "mia@example.com")):
        await _forgot(browser, email)
    assert len(gmail.sent) == 3

    assert (await _forgot(elsewhere)).status_code == 204
    assert len(gmail.sent) == 3
    seconds[0] += 15 * 60
    await _forgot(elsewhere)
    assert len(gmail.sent) == 4


async def test_the_fourth_from_one_address_is_told_to_wait_whoever_it_is_for(client, elsewhere, gmail):
    seconds = [1000.0]
    client.app.state.password_emails = TriesCount(3, 15 * 60, clock=lambda: seconds[0])
    for number in range(3):
        await _forgot(client, f"nobody{number}@example.com")
    seconds[0] += 60
    for email in ("mia@example.com", "nobody@example.com"):
        assert refusal_of(await _forgot(client, email)) == _too_many("14 minutes")
    assert gmail.sent == []

    # What was refused doesn't count for the email either.
    for _ in range(3):
        assert (await _forgot(elsewhere)).status_code == 204
    assert len(gmail.sent) == 3


# --- The new password ---


async def test_the_current_password_is_refused_and_the_link_still_works(client, gmail):
    token = await _token(client, gmail)
    refused = await _set_new(client, token, PASSWORD)
    assert refusal_of(refused) == (400, "bad_request", "That's your current password. Choose a new one.")
    assert await _still_has_the_old_password(client)

    assert (await _set_new(client, token)).status_code == 200
    assert refusal_of(await log_in(client, "Mia")) == WRONG


async def test_the_link_sets_a_new_password_and_the_old_one_no_longer_works(client, gmail):
    answer = await _set_new(client, await _token(client, gmail))

    assert (answer.status_code, answer.json()) == (200, {"wait_minutes": 0})
    assert "set-cookie" not in answer.headers
    assert refusal_of(await log_in(client, "Mia")) == WRONG
    assert (await log_in(client, "Mia", NEW_PASSWORD)).status_code == 200


async def test_it_ends_all_their_logins_and_nobody_elses(client, gmail):
    async with another_browser(client) as laptop, another_browser(client) as phone, another_browser(client) as raj:
        for browser, username in ((laptop, "Mia"), (phone, "Mia"), (raj, "Raj")):
            await log_in(browser, username)
        # On Raj's browser: it's Mia's password that changes, and Raj stays logged in.
        assert (await _set_new(raj, await _token(client, gmail))).status_code == 200

        assert [(await browser.get("/api/me")).status_code for browser in (laptop, phone, raj)] == [401, 401, 200]
    assert await _still_has_the_old_password(client, "Raj")


async def test_the_first_admin_can_too_and_stays_one(client, gmail):
    assert (await _set_new(client, await _token(client, gmail, "raj@example.com"))).status_code == 200
    assert (await log_in(client, "Raj", NEW_PASSWORD)).json()["role"] == "admin"


async def test_someone_waiting_still_waits_afterwards(client, engine, gmail):
    await set_person(engine, "Mia", "status", "waiting")
    assert (await _set_new(client, await _token(client, gmail))).status_code == 200
    assert (await log_in(client, "Mia", NEW_PASSWORD)).status_code == 403


async def test_the_audit_says_who_set_it_but_not_to_what(client, engine, gmail):
    token = await _token(client, gmail)
    await _set_new(client, token)

    [(action, done_by, done_to, old, new)] = await query_rows(
        engine, f"SELECT action, done_by, done_to, old_value, new_value FROM {AUDIT} WHERE action = 'password_reset'"
    )
    assert (action, done_by, done_to, old, new) == ("password_reset", "Mia", "Mia", None, None)


async def test_a_new_password_lets_a_locked_username_in_again_at_another_address(client, elsewhere, gmail):
    for number in range(5):
        await log_in(client, "Mia", f"guess {number}")
    assert (await log_in(elsewhere, "Mia")).status_code == 429

    assert (await _set_new(elsewhere, await _token(elsewhere, gmail))).json() == {"wait_minutes": 0}
    assert (await log_in(elsewhere, "Mia", NEW_PASSWORD)).status_code == 200


async def test_at_the_address_of_the_wrong_guesses_it_says_how_long_to_wait(client, gmail):
    seconds = [1000.0]
    client.app.state.wrong_passwords = TriesCount(5, 15 * 60, wait_from_last=True, clock=lambda: seconds[0])
    for number in range(5):
        await log_in(client, "Mia", f"guess {number}")
    seconds[0] += 150

    assert (await _set_new(client, await _token(client, gmail))).json() == {"wait_minutes": 13}
    assert refusal_of(await log_in(client, "Mia", NEW_PASSWORD)) == _too_many("13 minutes")
    seconds[0] += 13 * 60
    assert (await log_in(client, "Mia", NEW_PASSWORD)).status_code == 200


async def test_too_short_a_password_is_refused_and_the_link_still_works(client, gmail):
    token = await _token(client, gmail)
    refusal = refusal_of(await _set_new(client, token, "seven77"))
    assert refusal == (400, "bad_request", "password must be at least 8 characters")
    assert (await _set_new(client, token)).status_code == 200


# --- When the link no longer works ---


async def test_a_second_time_is_refused_even_with_the_same_password(client, gmail):
    token = await _token(client, gmail)
    assert (await _set_new(client, token)).status_code == 200
    assert refusal_of(await _set_new(client, token)) == NO_LONGER_WORKS


async def test_of_two_clicks_at_the_same_moment_one_counts(client, engine, gmail):
    token = await _token(client, gmail)
    answers = await at_once(
        engine,
        "SELECT 1 FROM dashboard_users FOR UPDATE",
        _set_new(client, token, "first password"),
        _set_new(client, token, "second password"),
    )
    assert sorted(answer.status_code for answer in answers) == [200, 409]
    winner = ("first password", "second password")[answers[1].status_code == 200]
    assert (await log_in(client, "Mia", winner)).status_code == 200
    assert await query_rows(engine, "SELECT count(*) FROM audit_records WHERE action = 'password_reset'") == [(1,)]


async def test_it_works_for_an_hour(client, gmail):
    clock = client.app.state.clock
    first, second = await _token(client, gmail), await _token(client, gmail, "raj@example.com")
    clock.time += timedelta(hours=1)
    assert (await _set_new(client, first)).status_code == 200
    clock.time += timedelta(seconds=1)
    assert refusal_of(await _set_new(client, second)) == NO_LONGER_WORKS


async def test_a_used_link_ends_the_other_links(client, gmail):
    first = await _token(client, gmail)
    client.app.state.clock.time += timedelta(minutes=5)
    second = await _token(client, gmail)
    assert (await _set_new(client, first)).status_code == 200
    assert refusal_of(await _set_new(client, second)) == NO_LONGER_WORKS


async def test_a_password_set_by_an_admin_ends_it(client, gmail):
    token = await _token(client, gmail)
    await log_in(client, "Raj")
    changed = await client.post("/api/people/password", json={"username": "Mia", "password": "from the admin"})
    assert changed.status_code == 204
    assert refusal_of(await _set_new(client, token)) == NO_LONGER_WORKS
    assert (await log_in(client, "Mia", "from the admin")).status_code == 200


@pytest.mark.parametrize("status", ["rejected", "removed"])
async def test_someone_removed_or_blocked_meanwhile_cannot_use_it(client, engine, gmail, status):
    token = await _token(client, gmail)
    before = await query_rows(engine, "SELECT password_hash FROM dashboard_users ORDER BY id")
    await set_person(engine, "Mia", "status", status)
    assert refusal_of(await _set_new(client, token)) == NO_LONGER_WORKS
    assert await query_rows(engine, "SELECT password_hash FROM dashboard_users ORDER BY id") == before


async def test_someone_removed_at_the_same_moment_cannot_use_it(client, engine, gmail):
    token = await _token(client, gmail)
    async with engine.connect() as admin:
        await admin.exec_driver_sql("UPDATE dashboard_users SET status = 'removed' WHERE username = 'Mia'")
        setting = asyncio.create_task(_set_new(client, token))
        async with engine.connect() as watcher:
            await wait_for_blocked(watcher, [setting])
        await admin.commit()
    assert refusal_of(await setting) == NO_LONGER_WORKS


async def test_no_part_of_it_can_be_changed(client, engine, gmail):
    token = await _token(client, gmail)
    person_id, works_until, signature = token.split(".")
    rajs_id = await run_sql(engine, "SELECT id FROM dashboard_users WHERE username = 'Raj'")
    made_up = [
        f"{rajs_id}.{works_until}.{signature}",
        f"{person_id}.{int(works_until) + 3600}.{signature}",
        f"{person_id}.{works_until}.{signature[:-1]}{'0' if signature[-1] != '0' else '1'}",
        f"{person_id}.{works_until}.{'0' * 64}",
        f"0{token}",
        f"{token}\n",
        token[:-1],
        token.upper(),
        "",
        "ü.1.1",
        "\x00",
        f"{'9' * 9}.{'9' * 10}.{signature}",
        f"{'9' * 5000}.{works_until}.{signature}",
    ]
    for wrong in made_up:
        assert refusal_of(await _set_new(client, wrong)) == NO_LONGER_WORKS, wrong[:100]
    assert (await _set_new(client, token)).status_code == 200


async def test_the_database_alone_is_not_enough_to_make_a_link(client, gmail, monkeypatch):
    """The signature depends on the secret in .env, and on one made for this purpose only."""
    token = await _token(client, gmail)
    monkeypatch.setenv("GATEWAY_KEY_SECRET", "A" * 43 + "=")
    assert refusal_of(await _set_new(client, token)) == NO_LONGER_WORKS
    assert derived_secret(password_links.LINK_PURPOSE) != derived_secret(b"something else")


async def test_a_link_that_does_not_work_costs_no_slow_hashing(client, monkeypatch):
    async def hashed(_password):
        raise AssertionError("hashed for a made-up link")

    monkeypatch.setattr(password_links, "hash_password", hashed)
    assert refusal_of(await _set_new(client, f"1.9999999999.{'0' * 64}")) == NO_LONGER_WORKS


async def test_a_link_sent_100_times_at_once_is_hashed_for_30_at_most(client, elsewhere, gmail, monkeypatch):
    token = await _token(client, gmail)
    hashed = []

    async def hash_password(password):
        hashed.append(password)
        return await passwords.hash_password(password)

    monkeypatch.setattr(password_links, "hash_password", hash_password)
    answers = await asyncio.gather(*(_set_new(client, token) for _ in range(100)))

    counts = Counter(answer.status_code for answer in answers)
    assert counts == {200: 1, 409: 29, 429: 70}
    assert len(hashed) <= 30
    assert refusal_of(await _set_new(client, token)) == _too_many("1 minute")
    assert refusal_of(await _set_new(elsewhere, token)) == NO_LONGER_WORKS


# --- The log ---


async def test_with_gmail_the_link_is_in_no_log_also_when_gmail_fails(client, gmail, capsys):
    token = await _token(client, gmail)
    gmail.error = TimeoutError("timed out")
    await _forgot(client)
    await _set_new(client, token)
    out, err = capsys.readouterr()
    assert "an email couldn't be sent: TimeoutError" in err
    assert "new-password#" not in out + err
    assert token.split(".")[2] not in out + err


def test_without_gmail_the_email_is_in_the_log_and_the_access_lines_have_no_secret(tmp_path, engine, key_secret):
    with started_gateway(tmp_path, dashboard_url="http://localhost:5173") as (port, gateway):
        connection = http.client.HTTPConnection("127.0.0.1", port, timeout=10)

        def post(path, **body):
            connection.request("POST", path, json.dumps(body), {"Content-Type": "application/json"})
            answer = connection.getresponse()
            answer.read()
            return answer.status

        assert post("/api/sign-up", username="Raj", password=PASSWORD, email="raj@example.com") == 200
        assert post("/api/forgot-password", email="raj@example.com") == 204
        lines = []
        for line in gateway.stdout:
            lines.append(line)
            if found := re.search(r"http://localhost:5173/new-password#(\S+)", line):
                break
        assert post("/api/new-password", token=found[1], password=NEW_PASSWORD) == 200
        connection.close()
        gateway.terminate()
        lines += gateway.stdout.readlines()

    assert any(line.startswith("Email to raj@example.com") for line in lines)
    assert sum(found[1] in line for line in lines) == 1  # only the email itself
    assert any('"POST /api/new-password HTTP/1.1" 200' in line for line in lines)
    assert not any(NEW_PASSWORD in line for line in lines)
