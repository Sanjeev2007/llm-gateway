"""Tasks 56 to 59: what one app's page reads."""
from datetime import datetime

import pytest
from sqlalchemy import text

from app.key_lock import lock_key
from tests.helpers import another_browser, running_gateway, send, set_person, sign_up


@pytest.fixture
async def admin(engine, app_key):
    """Raj's browser. He's the admin. There's one app, "Survey chat" (1), with one working key."""
    async with running_gateway() as running:
        await sign_up(running)
        yield running


@pytest.fixture
async def viewer(admin, engine):
    """Mia's browser. She's a viewer."""
    async with another_browser(admin) as browser:
        await sign_up(browser, "Mia", "mia@example.com")
        await set_person(engine, "Mia", "status", "approved")
        yield browser


async def _run(engine, query, **values):
    async with engine.begin() as conn:
        result = await conn.execute(text(query), values)
        return result.scalar() if result.returns_rows else None


async def _page(browser, app_id=1):
    answer = await browser.get(f"/api/apps/{app_id}")
    assert answer.status_code == 200
    return answer.json()


async def _add_request(engine, key_id, sent_at, *, month_id):
    """A request. With a budget month it passed the budget check, without one it was refused."""
    await _run(
        engine,
        "INSERT INTO requests (request_id, key_id, status, prompt, budget_month_id, sent_at)"
        " VALUES (gen_random_uuid()::text, :k, :st, 'Hi', :m, :s)",
        k=key_id,
        st="done" if month_id else "refused",
        m=month_id,
        s=sent_at,
    )


# --- Task 56: details and key ---


async def test_an_app_that_was_never_used_has_no_last_use(admin):
    assert (await _page(admin))["last_used"] is None


async def test_last_used_is_the_newest_request_that_passed_the_budget_check_through_any_key(admin, engine):
    old_key = await _run(
        engine, "INSERT INTO keys (key, app_id, cancelled) VALUES (:k, 1, true) RETURNING id", k=lock_key("gw_old1AAAA")
    )
    month_id = await _run(engine, "SELECT id FROM budget_months")
    when = {day: datetime(2026, 12, day, 10, 0).astimezone() for day in (1, 5, 9)}
    await _add_request(engine, 1, when[1], month_id=month_id)
    await _add_request(engine, old_key, when[5], month_id=month_id)
    await _add_request(engine, 1, when[9], month_id=None)  # refused: it didn't pass

    assert datetime.fromisoformat((await _page(admin))["last_used"]) == when[5]


async def test_the_full_key_is_never_in_what_the_page_loads(admin, viewer, app_key):
    await send(admin, app_key)
    await admin.post("/api/apps/1/key/show")
    for browser in (admin, viewer):
        assert app_key not in (await browser.get("/api/apps/1")).text


# --- Task 57: developers ---


async def test_the_page_lists_who_is_on_the_app_now(admin, viewer):
    for name in ("Sam", "Lea"):
        await admin.post("/api/apps/1/developers", json={"name": name, "email": f"{name.lower()}@example.com"})
    both = [
        {"id": 2, "name": "Lea", "email": "lea@example.com"},
        {"id": 1, "name": "Sam", "email": "sam@example.com"},
    ]
    assert (await _page(admin))["developers"] == both
    assert (await _page(viewer))["developers"] == both

    await admin.post("/api/apps/1/developers/1/remove")
    assert (await _page(admin))["developers"] == both[:1]
