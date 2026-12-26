"""Task 31: the role check that every dashboard address goes through."""
from datetime import timedelta
import re

from fastapi import Depends
from fastapi.routing import iter_route_contexts
import pytest

from app.core.dashboard_errors import logged_out, not_allowed, not_from_the_dashboard, not_logged_in, still_waiting
from app.services.role_check import Admin, check_role
from tests.helpers import PASSWORD, running_gateway, set_person, sign_up, sign_up_viewer

FASTAPIS_OWN_PAGES = ("/docs", "/docs/oauth2-redirect", "/redoc", "/openapi.json")
NOT_THE_DASHBOARD = {("GET", "/health"), ("POST", "/v1/chat/completions")} | {
    (method, path) for method in ("GET", "HEAD") for path in FASTAPIS_OWN_PAGES
}
OPEN_WITHOUT_A_LOGIN = {
    ("POST", "/api/sign-up"),
    ("POST", "/api/sign-up/check"),  # says only whether what's typed is taken, as signing up would
    ("POST", "/api/login"),
    ("POST", "/api/logout"),
    ("POST", "/api/forgot-password"),  # always the same answer
    ("POST", "/api/new-password"),  # the link in the email is what lets someone in
}
OPEN_WHILE_WAITING = {("GET", "/api/me")}
FAKE_MODE = ("PUT", "/api/providers/northwind/mode")
# Changes nothing: a POST only to keep what's typed out of the address.
LOOKS_BY_POST = {("POST", "/api/apps/search")}


@pytest.fixture
async def client(engine):
    """A browser in which nobody is logged in. Raj, the admin, has an account."""
    async with running_gateway() as running:
        await sign_up(running)
        running.cookies.clear()
        yield running


def _checked_addresses(app):
    """Every address the app has, by itself, except the ones that are open on purpose."""
    return {
        (method, route.path)
        for route in iter_route_contexts(app.routes)
        for method in route.methods
    } - NOT_THE_DASHBOARD - OPEN_WITHOUT_A_LOGIN


async def _not_refused(client, addresses, refusal):
    """The addresses that give any other answer than this refusal."""
    wrong = set()
    for method, path in addresses:
        answer = await client.request(method, re.sub(r"\{.+?\}", "1", path))
        if answer.status_code != refusal.http_status or f'"{refusal.type}"' not in answer.text:
            wrong.add((method, path))
    return wrong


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


async def test_every_address_that_changes_something_refuses_a_viewer(client, engine):
    await sign_up_viewer(client, engine)
    changes = {(method, path) for method, path in _checked_addresses(client.app) if method != "GET"}
    assert await _not_refused(client, changes, not_allowed()) == LOOKS_BY_POST


async def test_another_page_cannot_send_a_post_that_only_looks(client, engine):
    await sign_up_viewer(client, engine)
    answer = await client.post("/api/apps/search", json={}, headers={"Sec-Fetch-Site": "cross-site"})
    assert (answer.status_code, answer.json()["error"]["message"]) == (
        not_from_the_dashboard().http_status, not_from_the_dashboard().message
    )


async def test_every_people_address_refuses_a_viewer(client, engine):
    await sign_up_viewer(client, engine)
    addresses = {(method, path) for method, path in _checked_addresses(client.app) if path.startswith("/api/people")}
    assert addresses >= {("GET", "/api/people"), ("GET", "/api/people/more"), ("GET", "/api/people/person"),
                         ("GET", "/api/people/waiting")}  # so the walk does find addresses
    assert await _not_refused(client, addresses, not_allowed()) == set()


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
