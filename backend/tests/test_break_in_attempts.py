"""Task 108: made-up keys, wrong passwords and too many questions about names. Counted in memory, by address."""
import asyncio
import http.client

import httpx
import pytest

from app.core import tries_count
from app.core.tries_count import TriesCount
from app.services import key_check, logins
from app.services.key_check import KeyLookup
from scripts.seed import seed
from tests.helpers import (
    log_in,
    queries_of,
    query_rows,
    refusal_of,
    run_sql,
    running_gateway,
    send,
    set_person,
    sign_up,
    sign_up_viewer,
    started_gateway,
)

WRONG = (401, "wrong_details", "wrong username or password")
INVALID_KEY = (401, "invalid_key", "invalid key")
TOO_MANY_KEYS = (429, "too_many_wrong_keys", "too many wrong keys, try again later")


def _too_many(wait):
    return 429, "too_many_tries", f"Too many tries. Try again in {wait}."


class Seconds:
    """A clock that a test moves."""

    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


@pytest.fixture
def seconds():
    return Seconds()


@pytest.fixture
async def client(engine, key_secret, seconds):
    """A browser at 127.0.0.1. Raj, the admin, has an account. The gateway's counts go by the test's clock."""
    async with running_gateway() as running:
        state = running.app.state
        state.wrong_passwords = TriesCount(5, 15 * 60, wait_from_last=True, clock=seconds)
        state.sign_up_checks = TriesCount(30, 60, clock=seconds)
        state.key_lookup = KeyLookup(state.session_factory, seconds)
        await sign_up(running)
        yield running


@pytest.fixture
async def elsewhere(client):
    """Someone at another address."""
    transport = httpx.ASGITransport(app=client.app, client=("10.0.0.2", 1234))
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as browser:
        yield browser


# --- Wrong passwords ---


async def _guess(browser, times, username="Raj"):
    """Wrong passwords, each answered as one."""
    for number in range(times):
        assert refusal_of(await log_in(browser, username, f"guess {number}")) == WRONG


async def test_after_5_wrong_passwords_the_right_one_is_refused_for_15_minutes(client, seconds):
    await _guess(client, 4)
    seconds.now += 14 * 60  # the 15 minutes count from the 5th, not from the 1st
    await _guess(client, 1)

    assert refusal_of(await log_in(client, "Raj")) == _too_many("15 minutes")
    seconds.now += 14 * 60
    assert refusal_of(await log_in(client, "Raj")) == _too_many("1 minute")
    seconds.now += 60
    assert (await log_in(client, "Raj")).status_code == 200


async def test_wrong_passwords_more_than_15_minutes_ago_do_not_count(client, seconds):
    await _guess(client, 4)
    seconds.now += 15 * 60
    await _guess(client, 4)
    assert (await log_in(client, "Raj")).status_code == 200


async def test_a_username_is_refused_at_every_address_and_in_any_capitals(client, elsewhere):
    await _guess(client, 3)
    await _guess(elsewhere, 2, "rAJ")
    assert refusal_of(await log_in(elsewhere, "RAJ")) == _too_many("15 minutes")


async def test_an_address_is_refused_for_every_username(client, elsewhere):
    # Also names that nobody has, or can have: being refused doesn't tell which exist.
    for username in ("Mia", "Tom", "", "ra\x00j", "x" * 255):
        await _guess(client, 1, username)

    assert refusal_of(await log_in(client, "Raj")) == _too_many("15 minutes")
    assert (await log_in(elsewhere, "Raj")).status_code == 200


async def test_no_password_is_checked_while_refused(client, monkeypatch):
    await _guess(client, 5)

    async def refuse(*_):
        raise AssertionError("a password was checked")

    monkeypatch.setattr(logins, "password_matches", refuse)
    assert (await log_in(client, "Raj")).status_code == 429


async def test_of_20_guesses_at_the_same_moment_5_are_checked(client):
    answers = await asyncio.gather(*[log_in(client, "Raj", f"guess {number}") for number in range(20)])
    assert sorted(answer.status_code for answer in answers) == [401] * 5 + [429] * 15


async def test_ten_people_at_one_address_can_log_in_at_the_same_moment(client):
    answers = await asyncio.gather(*[log_in(client, "Raj") for _ in range(10)])
    assert [answer.status_code for answer in answers] == [200] * 10


async def test_a_capital_that_python_lowers_differently_is_no_second_count(client, elsewhere):
    await sign_up(client, "irma", "irma@example.com")
    await _guess(client, 4, "irma")
    # The database takes this for irma too.
    assert refusal_of(await log_in(elsewhere, "\u0130rma"))[1] == "waiting"
    await _guess(client, 1, "\u0130rma")
    await _guess(elsewhere, 4, "irma")
    assert (await log_in(elsewhere, "\u0130rma")).status_code == 429


async def test_the_right_password_clears_the_usernames_count_but_not_the_address(client, elsewhere):
    await _guess(client, 4)
    assert (await log_in(client, "Raj")).status_code == 200

    await _guess(client, 1)  # the 5th from this address
    assert (await log_in(client, "Raj")).status_code == 429
    await _guess(elsewhere, 3)  # with the one above, only 4 for the username
    assert (await log_in(elsewhere, "Raj")).status_code == 200


async def test_the_right_password_of_someone_waiting_clears_their_count(client, elsewhere):
    await sign_up(client, "Mia", "mia@example.com")
    await _guess(client, 4, "Mia")
    assert (await log_in(client, "Mia")).status_code == 403
    await _guess(elsewhere, 4, "Mia")
    assert (await log_in(elsewhere, "Mia")).status_code == 403


async def test_a_removed_person_cannot_tell_that_the_password_was_right(client, engine):
    await sign_up_viewer(client, engine)
    await set_person(engine, "Mia", "status", "removed")
    for _ in range(5):
        assert refusal_of(await log_in(client, "Mia")) == WRONG
    assert (await log_in(client, "Mia")).status_code == 429


async def test_a_login_that_breaks_off_is_no_wrong_password(client, monkeypatch):
    async def break_off(*_):
        raise RuntimeError("no connection")

    with monkeypatch.context() as broken:
        broken.setattr(logins, "password_matches", break_off)
        for _ in range(5):
            with pytest.raises(RuntimeError):
                await log_in(client, "Raj")
    assert (await log_in(client, "Raj")).status_code == 200


async def test_a_new_password_from_an_admin_lets_the_person_in_again(client, elsewhere, engine):
    await sign_up_viewer(elsewhere, engine)
    await _guess(elsewhere, 2, "Mia")
    await _guess(client, 3, "Mia")
    assert (await log_in(elsewhere, "Mia")).status_code == 429

    changed = await client.post("/api/people/password", json={"username": "Mia", "password": "battery staple"})
    assert changed.status_code == 204
    assert (await log_in(elsewhere, "Mia", "battery staple")).status_code == 200


# --- Questions about names at sign-up ---


async def test_sign_up_answers_30_questions_a_minute_and_still_works_after(client, elsewhere, seconds):
    async def ask(browser):
        return await browser.post("/api/sign-up/check", json={"username": "Raj"})

    for _ in range(30):
        assert (await ask(client)).status_code == 200
    assert refusal_of(await ask(client)) == _too_many("1 minute")
    assert (await ask(elsewhere)).status_code == 200
    assert (await sign_up(client, "Mia", "mia@example.com")).status_code == 200

    seconds.now += 60
    assert (await ask(client)).status_code == 200


# --- Made-up keys ---


async def _send_made_up(browser, times):
    for number in range(times):
        assert refusal_of(await send(browser, f"gw_made_up_{number}")) == INVALID_KEY


async def test_after_20_made_up_keys_in_a_minute_the_next_costs_the_database_nothing(client, elsewhere, seconds):
    await _send_made_up(client, 1)
    seconds.now += 30
    await _send_made_up(client, 19)
    assert refusal_of(await send(client, "gw_made_up")) == TOO_MANY_KEYS  # reads the known keys

    async def one_more(browser):
        assert refusal_of(await send(browser, "gw_made_up")) == TOO_MANY_KEYS
        assert refusal_of(await send(browser, None)) == TOO_MANY_KEYS

    assert await queries_of(client, one_more) == []
    await _send_made_up(elsewhere, 1)

    seconds.now += 30  # the first of the 20 is a minute old
    await _send_made_up(client, 1)
    assert refusal_of(await send(client, "gw_made_up")) == TOO_MANY_KEYS


async def test_refused_made_up_keys_are_not_in_the_request_log(client, engine):
    await _send_made_up(client, 20)
    answer = await send(client, "gw_made_up")

    assert "request_id" not in answer.json()["error"]
    assert await query_rows(engine, "SELECT count(*) FROM requests") == [(20,)]


async def test_requests_without_a_key_count_too(client):
    for _ in range(20):
        assert refusal_of(await send(client, None)) == INVALID_KEY
    assert refusal_of(await send(client, None)) == TOO_MANY_KEYS


@pytest.mark.parametrize("change", ["gateway_keys SET is_cancelled = true", "apps SET is_deleted = true"])
async def test_a_key_that_stopped_working_is_not_made_up(client, engine, app_key, change):
    await run_sql(engine, f"UPDATE {change}")
    for _ in range(21):
        assert (await send(client, app_key)).status_code == 401
    await _send_made_up(client, 1)


async def test_a_cancelled_key_is_told_so_and_logged_during_a_flood_too(client, engine, app_key):
    await run_sql(engine, "UPDATE gateway_keys SET is_cancelled = true")
    await _send_made_up(client, 20)
    assert refusal_of(await send(client, app_key)) == (401, "key_cancelled", "key cancelled")
    assert await query_rows(engine, "SELECT count(*) FROM requests WHERE gateway_key_id = 1") == [(1,)]


async def test_a_new_key_gets_its_first_30_requests_through_at_once(client, engine, app_key, monkeypatch):
    await run_sql(engine, "UPDATE apps SET max_running_requests = 30")
    monkeypatch.setattr(client.app.state.key_lookup, "_read_known_keys", None)  # not needed: it's no flood
    answers = await asyncio.gather(*[send(client, app_key) for _ in range(30)])
    assert [answer.status_code for answer in answers] == [200] * 30


async def test_a_slow_lookup_of_one_key_does_not_hold_up_another(client, app_key, monkeypatch):
    real_find_key, go_on = key_check.find_key, asyncio.Event()

    async def slow_for_made_up(session, plain_key):
        if plain_key != app_key:
            await go_on.wait()
        return await real_find_key(session, plain_key)

    monkeypatch.setattr(key_check, "find_key", slow_for_made_up)
    slow = asyncio.create_task(send(client, "gw_made_up"))
    await asyncio.sleep(0)
    assert (await asyncio.wait_for(send(client, app_key), timeout=10)).status_code == 200
    assert not slow.done()
    go_on.set()
    assert refusal_of(await slow) == INVALID_KEY


async def test_after_a_failed_read_of_the_keys_the_next_request_reads_them_again(client, app_key, monkeypatch):
    await _send_made_up(client, 20)
    lookup = client.app.state.key_lookup

    def no_connection():
        raise RuntimeError("no connection")

    with monkeypatch.context() as broken:
        broken.setattr(lookup, "_session_factory", no_connection)
        with pytest.raises(RuntimeError):
            await send(client, app_key)
    assert (await send(client, app_key)).status_code == 200


async def test_real_keys_get_through_a_flood_and_are_read_every_10_seconds_at_most(client, engine, app_key, seconds):
    await _send_made_up(client, 20)

    async def flood(browser):
        for _ in range(3):
            assert refusal_of(await send(browser, "gw_made_up")) == TOO_MANY_KEYS

    assert len([query for query in await queries_of(client, flood) if "SELECT" in query]) == 1
    # The gateway has never seen this one.
    assert (await send(client, app_key)).status_code == 200

    new_key = await seed(engine, "Other")
    seconds.now += 10
    assert (await send(client, new_key)).status_code == 200


async def test_a_thousand_made_up_keys_at_once_and_a_real_app_in_between(client, engine, app_key):
    answers = []

    async def flood(browser):
        keys = [f"gw_made_up_{number}" for number in range(1000)]
        keys.insert(500, app_key)
        answers.extend(await asyncio.gather(*[send(browser, key) for key in keys]))

    queries = await queries_of(client, flood)

    assert answers.pop(500).status_code == 200
    assert sorted(answer.status_code for answer in answers) == [401] * 20 + [429] * 980
    # The 20, the known keys once, and the real one.
    assert len([query for query in queries if "key_fingerprint" in query]) == 22


async def test_the_log_says_how_many_were_refused_in_one_line_without_a_key(client, monkeypatch, caplog):
    monkeypatch.setattr(key_check.log, "disabled", False)  # building the test database's tables turned it off
    monkeypatch.setattr(key_check, "REFUSALS_LOGGED_EVERY", 1)
    await _send_made_up(client, 20)
    await asyncio.gather(*[send(client, "gw_made_up") for _ in range(7)])
    assert caplog.messages == []
    async with asyncio.timeout(10):
        while not caplog.messages:
            await asyncio.sleep(0.05)

    assert caplog.messages == ["Too many wrong keys: 7 requests refused in the last minute."]


def test_an_address_that_a_request_makes_up_is_not_believed(tmp_path, app_key):
    with started_gateway(tmp_path) as (port, _):
        connection = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
        statuses = []
        for number in range(21):
            headers = {"Authorization": "Bearer gw_made_up", "X-Forwarded-For": f"10.0.0.{number}"}
            connection.request("POST", "/v1/chat/completions", body="{}", headers=headers)
            answer = connection.getresponse()
            answer.read()
            statuses.append(answer.status)
        connection.close()
    assert statuses == [401] * 20 + [429]


# --- The counts themselves ---


def test_old_names_are_forgotten_and_never_more_than_the_most_are_kept(seconds, monkeypatch):
    monkeypatch.setattr(tries_count, "MOST_NAMES", 3)
    counts = TriesCount(1, 60, clock=seconds)
    for name in "abcd":
        counts.add(name)
    assert [counts.seconds_left(name) for name in "abcd"] == [0, 60, 60, 60]

    seconds.now += 60
    counts.add("e")
    assert list(counts._tries) == ["e"]
