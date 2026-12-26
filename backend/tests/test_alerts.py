"""Task 88: what's wrong now, for the notification center."""
from datetime import timedelta

import pytest

from tests.helpers import query_rows, running_gateway, sign_up, viewer_of


@pytest.fixture
async def admin(engine, app_key):
    """Raj's browser. He's the admin. There's one app, "Survey chat" (1), with $50 a month at Northwind."""
    async with running_gateway() as running:
        await sign_up(running)
        yield running


@pytest.fixture
async def viewer(admin, engine):
    """Mia's browser. She's a viewer."""
    async with viewer_of(admin, engine) as browser:
        yield browser


async def _alerts(browser):
    answer = await browser.get("/api/alerts")
    assert answer.status_code == 200, answer.text
    return answer.json()


async def test_nothing_wrong_is_an_empty_list_for_admins_and_viewers(admin, viewer):
    for browser in (admin, viewer):
        assert await _alerts(browser) == {"alerts": [], "more": 0}


async def test_asking_for_the_alerts_isnt_using_the_dashboard(admin, viewer, engine):
    last_used = "SELECT last_used_at FROM logins ORDER BY id"
    signed_up_at = await query_rows(engine, last_used)
    clock = admin.app.state.clock
    start = clock.now()

    clock.now = lambda: start + timedelta(hours=20)
    await _alerts(viewer)

    assert await query_rows(engine, last_used) == signed_up_at
    clock.now = lambda: start + timedelta(hours=25)
    answer = await viewer.get("/api/alerts")
    assert (answer.status_code, answer.json()["error"]["type"]) == (401, "logged_out")
