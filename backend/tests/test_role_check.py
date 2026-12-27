"""Tasks 31 and 98: the role check that every dashboard address goes through, and what a viewer may see."""
from datetime import timedelta
import re

from fastapi import Depends
from fastapi.routing import iter_route_contexts
import pytest
from sqlalchemy import select

from app.core.dashboard_errors import logged_out, not_allowed, not_from_the_dashboard, not_logged_in, still_waiting
from app.models import Base
from app.services.role_check import BY_ITSELF, Admin, check_role
from tests.helpers import (
    PASSWORD,
    add_record,
    another_browser,
    query_rows,
    run_sql,
    running_gateway,
    save_key,
    send,
    set_person,
    sign_up,
    sign_up_viewer,
)

# Open on purpose, each with its reason. A new address that's open fails the tests below until it's in one of these.
FASTAPIS_OWN_PAGES = ("/docs", "/docs/oauth2-redirect", "/redoc", "/openapi.json")  # the addresses, no data
NOT_THE_DASHBOARD = {
    ("GET", "/health"),  # says only whether the gateway and its database are up
    ("POST", "/v1/chat/completions"),  # for the apps, which show their key instead
    ("GET", "/v1/default-model"),  # for the apps too
} | {(method, path) for method in ("GET", "HEAD") for path in FASTAPIS_OWN_PAGES}
OPEN_WITHOUT_A_LOGIN = {
    ("POST", "/api/sign-up"),  # nobody has an account before it
    ("POST", "/api/sign-up/check"),  # says only whether what's typed is taken, as signing up would
    ("POST", "/api/login"),  # the password is what lets someone in
    ("POST", "/api/logout"),  # ends only the login that's sent along
    ("POST", "/api/forgot-password"),  # always the same answer
    ("POST", "/api/new-password"),  # the link in the email is what lets someone in
}
OPEN_WHILE_WAITING = {("GET", "/api/me")}
FAKE_MODE = ("PUT", "/api/providers/northwind/mode")
# Changes nothing: a POST only to keep what's typed out of the address.
LOOKS_BY_POST = {("POST", "/api/apps/search")}
LOOKS_FOR_ADMINS = {
    ("GET", "/api/audit"),
    ("GET", "/api/audit/filters"),
    ("GET", "/api/people"),
    ("GET", "/api/people/more"),
    ("GET", "/api/people/person"),
    ("GET", "/api/people/waiting"),
}


# The same rules hold for what a person asks for and for what an open page asks by itself (task 92).
@pytest.fixture(params=[{}, {BY_ITSELF: "1"}], ids=["asked_by_a_person", "asked_by_itself"])
async def client(engine, request):
    """A browser in which nobody is logged in. Raj, the admin, has an account."""
    async with running_gateway() as running:
        await sign_up(running)
        running.cookies.clear()
        running.headers.update(request.param)
        yield running


@pytest.fixture
async def filled(client, engine, app_key):
    """The gateway has something behind each address: "Survey chat" (1) with a request, a cancelled key and Sam (1),
    an audit, and Wanda, who waits for approval. Nobody is logged in on the client. Gives the request's code."""
    await save_key(engine, 1, "gw_cancelled1234", cancelled=True)
    await send(client, app_key)
    async with another_browser(client) as raj, another_browser(client) as wanda:
        await raj.post("/api/login", json={"username": "Raj", "password": PASSWORD})
        await raj.post("/api/apps/1/developers", json={"name": "Sam", "email": "sam@example.com"})
        await raj.post("/api/apps/1/key/show")
        await sign_up(wanda, "Wanda", "wanda@example.com")
    await add_record(engine, "app_renamed", when=client.app.state.clock.now(), app_id=1, old_value="Old chat")
    return await run_sql(engine, "SELECT request_code FROM requests")


def _checked_addresses(app):
    """Every address the app has, by itself, except the ones that are open on purpose."""
    return {
        (method, route.path)
        for route in iter_route_contexts(app.routes)
        for method in route.methods
    } - NOT_THE_DASHBOARD - OPEN_WITHOUT_A_LOGIN


def _changing_addresses(app):
    return {(method, path) for method, path in _checked_addresses(app) if method != "GET"}


def _filled_in(path, **values):
    """The address with these values in it. 1 for the others, which are ids."""
    return re.sub(r"\{(\w+).*?\}", lambda part: values.get(part[1], "1"), path)


async def _not_refused(client, addresses, refusal):
    """The addresses that give any other answer than this refusal.

    Nothing is sent along. So one that refuses only after reading what was sent is in it too: it says what's missing."""
    wrong = set()
    for method, path in addresses:
        answer = await client.request(method, _filled_in(path, name="openai"))
        if answer.status_code != refusal.http_status or f'"{refusal.type}"' not in answer.text:
            wrong.add((method, path))
    return wrong


async def _all_there_is(client, engine):
    """Every row in the database, and the fake provider's mode, which is only in memory. Of a login only its id: when
    it was last used moves with every look."""
    rows = {}
    async with engine.connect() as conn:
        for table in Base.metadata.sorted_tables:
            columns = [table.c.id] if table.name == "logins" else table.columns
            rows[table.name] = sorted(map(repr, await conn.execute(select(*columns))))
    return rows, client.app.state.providers["northwind"].mode


async def test_every_address_refuses_someone_without_a_login(client):
    addresses = _checked_addresses(client.app)
    assert addresses >= {FAKE_MODE, ("GET", "/api/me")}  # so the walk does find addresses
    assert await _not_refused(client, addresses, not_logged_in()) == set()


async def test_every_address_refuses_a_login_that_has_ended(client):
    await sign_up(client, "Mia", "mia@example.com")
    a_day_later = client.app.state.clock.now() + timedelta(hours=25)
    client.app.state.clock.now = lambda: a_day_later
    assert await _not_refused(client, _checked_addresses(client.app), logged_out()) == set()


@pytest.mark.parametrize("status", ["rejected", "removed"])
async def test_every_address_refuses_a_rejected_or_removed_person_with_a_login(client, engine, status):
    await sign_up(client, "Mia", "mia@example.com")
    await set_person(engine, "Mia", "status", status)
    assert await _not_refused(client, _checked_addresses(client.app), logged_out()) == set()


async def test_every_address_but_who_am_i_refuses_a_waiting_person(client):
    await sign_up(client, "Mia", "mia@example.com")
    assert await _not_refused(client, _checked_addresses(client.app), still_waiting()) == OPEN_WHILE_WAITING


@pytest.mark.parametrize(
    ("who", "refusal", "allowed"),
    [("nobody", not_logged_in(), set()), ("waiting", still_waiting(), set()), ("viewer", not_allowed(), LOOKS_BY_POST)],
)
async def test_every_address_that_changes_something_refuses_all_but_admins(
    client, engine, filled, who, refusal, allowed
):
    if who == "waiting":
        await sign_up(client, "Mia", "mia@example.com")
    if who == "viewer":
        await sign_up_viewer(client, engine)
    before = await _all_there_is(client, engine)

    assert await _not_refused(client, _changing_addresses(client.app), refusal) == allowed
    assert await _all_there_is(client, engine) == before


async def _looks(browser, request_code):
    """What every address that only looks answers this person, by address."""
    addresses = {address for address in _checked_addresses(browser.app) if address[0] == "GET"} | LOOKS_BY_POST
    needed = {"by": "app", "list": "people", "username": "Wanda"}  # what some can't do without
    return {
        (method, path): await browser.request(
            method,
            _filled_in(path, request_code=request_code),
            params=needed | ({"after": "Raj"} if path == "/api/people/more" else {}),
            json=None if method == "GET" else {"search": "a"},
        )
        for method, path in addresses
    }


async def test_a_viewer_can_look_at_everything_but_people_and_the_audit(client, engine, filled):
    await sign_up_viewer(client, engine)
    before = await _all_there_is(client, engine)

    answers = await _looks(client, filled)

    refused = {address for address, answer in answers.items() if answer.status_code == 403}
    assert refused == LOOKS_FOR_ADMINS
    assert {answer.status_code for address, answer in answers.items() if address not in refused} == {200}
    assert await _all_there_is(client, engine) == before  # so none of them changes something as a GET


async def test_nothing_a_viewer_gets_holds_what_only_admins_may_see(client, engine, filled, app_key):
    await sign_up_viewer(client, engine)
    # Who waits, everyone's email, what the audit says and who looked at a key.
    for_admins = ["Wanda", "wanda@example.com", "raj@example.com", '"waiting"', "Old chat", "last_looked"]
    for_nobody = [app_key, "gw_cancelled1234"]
    for column in ("password_hash FROM dashboard_users", "cookie_secret FROM logins",
                   "encrypted_key FROM gateway_keys", "key_fingerprint FROM gateway_keys"):
        for_nobody += [value for (value,) in await query_rows(engine, f"SELECT {column}")]

    async def found(words):
        answers = await _looks(client, filled)
        return {(word, path) for (_, path), answer in answers.items() for word in words if word in answer.text}

    assert await found(for_admins + for_nobody) == set()
    await set_person(engine, "Mia", "role", "admin")
    assert {word for word, _ in await found(for_admins + for_nobody)} == set(for_admins)  # so they are there to find


async def test_another_page_cannot_send_a_post_that_only_looks(client, engine):
    await sign_up_viewer(client, engine)
    answer = await client.post("/api/apps/search", json={}, headers={"Sec-Fetch-Site": "cross-site"})
    assert (answer.status_code, answer.json()["error"]["message"]) == (
        not_from_the_dashboard().http_status, not_from_the_dashboard().message
    )


async def test_an_address_added_without_the_check_is_caught(client):
    @client.app.get("/api/forgotten/{name}")
    async def forgotten(name: str):
        return name

    found = await _not_refused(client, _checked_addresses(client.app), not_logged_in())
    assert found == {("GET", "/api/forgotten/{name}")}


async def test_viewer_can_look_except_where_only_admins_can(client, engine):
    @client.app.get("/api/page", dependencies=[Depends(check_role)])
    async def page():
        return "for everyone"

    @client.app.get("/api/admin-page", dependencies=[Depends(check_role)])
    async def admin_page(admin: Admin):
        return admin.username

    await sign_up_viewer(client, engine)
    assert (await client.get("/api/page")).json() == "for everyone"
    assert await _not_refused(client, {("GET", "/api/admin-page")}, not_allowed()) == set()
    await set_person(engine, "Mia", "role", "admin")
    assert (await client.get("/api/admin-page")).json() == "Mia"


async def test_changed_role_counts_at_the_next_request(client, engine):
    await sign_up_viewer(client, engine)
    for role, status in (("viewer", 403), ("admin", 200), ("viewer", 403)):
        await set_person(engine, "Mia", "role", role)
        answer = await client.request(*FAKE_MODE, json={"mode": "normal"})
        assert answer.status_code == status


async def test_refusal_comes_before_the_fields_are_checked(client):
    answer = await client.request(*FAKE_MODE, json={"mode": "unknown"})
    assert (answer.status_code, answer.json()["error"]["type"]) == (401, "not_logged_in")


async def _change_mode_from(client, headers):
    """Raj, the admin, changes Northwind's mode. Gives the answer and the mode after it."""
    await client.post("/api/login", json={"username": "Raj", "password": PASSWORD})
    answer = await client.request(*FAKE_MODE, json={"mode": "slow"}, headers=headers)
    return answer, client.app.state.providers["northwind"].mode


@pytest.mark.parametrize("sender", ["same-site", "cross-site"])
async def test_change_sent_by_another_page_is_refused(client, sender):
    answer, mode = await _change_mode_from(client, {"Sec-Fetch-Site": sender})
    assert (answer.status_code, answer.json()["error"]["message"]) == (403, not_from_the_dashboard().message)
    assert mode == "normal"


@pytest.mark.parametrize("headers", [{"Sec-Fetch-Site": "same-origin"}, {}])
async def test_change_sent_by_the_dashboard_or_without_a_browser_works(client, headers):
    answer, mode = await _change_mode_from(client, headers)
    assert (answer.status_code, mode) == (200, "slow")


@pytest.mark.parametrize("sender", ["same-site", "cross-site"])
async def test_looking_is_allowed_from_any_page(client, sender):
    @client.app.get("/api/page", dependencies=[Depends(check_role)])
    async def page():
        return "for everyone"

    await client.post("/api/login", json={"username": "Raj", "password": PASSWORD})
    assert (await client.get("/api/page", headers={"Sec-Fetch-Site": sender})).status_code == 200
