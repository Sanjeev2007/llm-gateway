"""Tasks 56 to 59: what one app's page reads."""
import asyncio
from datetime import date, datetime
from decimal import Decimal

import pytest
from sqlalchemy import event, text

from app.key_lock import lock_key
from app.providers.base import Provider, ProviderChunk
from app.top_ups import add_months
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

    key_id = (await _page(admin))["key"]["id"]
    await admin.post("/api/apps/1/developers/1/remove", json={"key_id": key_id})
    assert (await _page(admin))["developers"] == both[:1]


# --- Task 58: budgets ---

TODAY = date(2026, 12, 23)


async def _set_month(engine, starts_on, *, spent=0):
    """Give the app's Northwind budget another month, with $50 added."""
    await _run(
        engine,
        "INSERT INTO budget_months (budget_id, starts_on, added, spent) SELECT id, :d, 50, :s FROM budgets",
        d=starts_on,
        s=Decimal(spent),
    )


async def _months_from(engine, *starts_on):
    """The app's Northwind budget as it would be with only these months, without requests in them."""
    await _run(engine, "DELETE FROM budget_months")
    for day in starts_on:
        await _set_month(engine, day)


def _move_to(browser, today):
    browser.app.state.clock.today = lambda: today


async def _starts(browser):
    [budget] = (await _page(browser))["budgets"]
    return [month["starts_on"] for month in budget["months"]]


async def _ended(browser):
    [budget] = (await _page(browser))["budgets"]
    return [month["ended"] for month in budget["months"]]


async def test_each_company_is_shown_with_its_money_and_months_newest_first(admin, viewer, engine):
    await admin.post(
        "/api/apps/1/budgets",
        json={"budgets": [
            {"company": "anthropic", "monthly_amount": "0", "alert_amount": None},
            {"company": "openai", "monthly_amount": "12.50", "alert_amount": "2"},
        ]},
    )
    today = date.today()
    await _run(
        engine,
        "UPDATE budget_months SET starts_on = :d, spent = 1.25 WHERE budget_id ="
        " (SELECT id FROM budgets WHERE company = 'northwind')",
        d=add_months(today, -1),
    )
    await _run(
        engine,
        "INSERT INTO budget_months (budget_id, starts_on, carried_over, added, spent)"
        " SELECT id, :d, 48.75, 50, 0.0001024 FROM budgets WHERE company = 'northwind'",
        d=today,
    )

    page = await _page(viewer)
    assert page["price_list"] == "real"
    assert page["limits"] == {"requests_per_minute": 60, "tokens_per_minute": 60000, "max_running": 5}
    assert page["budgets"] == [
        {
            "company": "openai", "monthly_amount": "12.50", "alert_amount": "2.00", "left": "12.50",
            "reserved": "0.00", "months": [{"starts_on": str(today), "added": "12.50", "spent": "0.00", "ended": False}],
        },
        {
            "company": "anthropic", "monthly_amount": "0.00", "alert_amount": None, "left": "0.00",
            "reserved": "0.00", "months": [{"starts_on": str(today), "added": "0.00", "spent": "0.00", "ended": False}],
        },
        {
            "company": "northwind", "monthly_amount": "50.00", "alert_amount": "10.00", "left": "98.7498976",
            "reserved": "0.00",
            "months": [
                {"starts_on": str(today), "added": "50.00", "spent": "0.0001024", "ended": False},
                {"starts_on": str(add_months(today, -1)), "added": "50.00", "spent": "1.25", "ended": True},
            ],
        },
    ]


async def test_a_request_waiting_across_a_top_up_date_stays_in_left_and_reserved(engine, app_key):
    started, finish = asyncio.Event(), asyncio.Event()

    class SlowProvider(Provider):
        async def stream_chat(self, model, messages, max_tokens=500):
            started.set()
            await finish.wait()
            yield ProviderChunk(text="Hello", tokens_in=100, tokens_out=100)

    async def money(browser):
        [budget] = (await _page(browser))["budgets"]
        return Decimal(budget["left"]), Decimal(budget["reserved"]), len(budget["months"])

    async with running_gateway(providers={"northwind": SlowProvider()}) as admin:
        await sign_up(admin)
        request = asyncio.create_task(send(admin, app_key))
        await asyncio.wait_for(started.wait(), timeout=5)
        _, held, _ = await money(admin)
        assert held > 0
        assert await money(admin) == (50, held, 1)

        _move_to(admin, add_months(date.today(), 1))  # opening the page adds the month that is due
        assert await money(admin) == (100, held, 2)

        finish.set()
        assert (await request).status_code == 200
        # 100 tokens in at $0.10 and 100 out at $0.40 per million.
        assert await money(admin) == (Decimal("99.99995"), 0, 2)


async def test_a_budget_that_stopped_gets_no_month_and_a_restarted_one_gets_its_next(admin, engine):
    _move_to(admin, TODAY)
    await _months_from(engine, date(2026, 7, 23), date(2026, 8, 23), date(2026, 9, 23))
    assert await _starts(admin) == ["2026-09-23", "2026-08-23", "2026-07-23"]

    # Started again in December, after stopping, with no request yet.
    await _months_from(engine, date(2026, 7, 23), date(2026, 8, 23), date(2026, 12, 20))
    _move_to(admin, date(2027, 1, 20))
    assert (await _starts(admin))[0] == "2027-01-20"


async def test_a_stopped_budgets_newest_month_is_over_once_its_next_top_up_date_comes(admin, engine):
    _move_to(admin, date(2026, 10, 22))
    await _months_from(engine, date(2026, 7, 23), date(2026, 8, 23), date(2026, 9, 23))  # unused: it stops
    assert await _ended(admin) == [False, True, True]

    _move_to(admin, date(2026, 10, 23))
    assert await _ended(admin) == [True, True, True]


async def test_a_budget_of_0_dollars_has_an_ended_month_and_no_newer_one(admin, engine):
    await _run(engine, "UPDATE budgets SET monthly_amount = 0")
    await _months_from(engine, date(2026, 11, 23))
    _move_to(admin, TODAY)
    assert await _starts(admin) == ["2026-11-23"]
    assert await _ended(admin) == [True]


async def test_the_next_top_up_date_keeps_the_day_the_budget_started_on(admin, engine):
    _move_to(admin, date(2027, 3, 30))
    await _run(engine, "UPDATE budgets SET monthly_amount = 0")
    await _months_from(engine, date(2027, 1, 31), date(2027, 2, 28))  # the next is 31 March, not 28
    assert await _ended(admin) == [False, True]


async def test_a_deleted_app_gets_no_top_up_when_its_page_opens(admin, engine):
    await _months_from(engine, TODAY)
    await admin.post("/api/apps/1/delete")
    _move_to(admin, add_months(TODAY, 1))
    assert await _starts(admin) == [str(TODAY)]


async def test_the_page_takes_the_same_queries_however_much_there_is(admin, engine):
    async def queries():
        seen = []

        def count(*_):
            seen.append(1)

        database = admin.app.state.engine.sync_engine
        event.listen(database, "before_cursor_execute", count)
        try:
            await _page(admin)
        finally:
            event.remove(database, "before_cursor_execute", count)
        return len(seen)

    await _months_from(engine, TODAY)
    _move_to(admin, TODAY)
    for_one_month = await queries()

    month_id = await _run(engine, "SELECT id FROM budget_months")
    for months_ago in range(1, 6):
        await _set_month(engine, add_months(TODAY, -months_ago))
        await _add_request(engine, 1, datetime(2026, 12, months_ago).astimezone(), month_id=month_id)
    assert await queries() == for_one_month


# --- Task 59: a deleted app ---


async def test_a_deleted_apps_page_still_has_its_name_cancelled_key_and_months(admin, viewer, app_key):
    await admin.post("/api/apps/1/developers", json={"name": "Sam", "email": "sam@example.com"})
    await send(admin, app_key)
    await admin.post("/api/apps/1/delete")

    for browser in (admin, viewer):
        page = await _page(browser)
        assert (page["name"], page["deleted"], page["key"], page["developers"]) == ("Survey chat", True, None, [])
        assert [(key["start"], key["cancelled_by"]) for key in page["cancelled_keys"]] == [(app_key[:7] + "…", "Raj")]
        [budget] = page["budgets"]
        assert [month["ended"] for month in budget["months"]] == [True]  # nothing more comes
        assert page["last_used"] is not None

    # The audit still says its name. That its requests do is in test_delete_app.py.
    assert "Deleted Survey chat" in [record["what"] for record in (await admin.get("/api/audit")).json()["records"]]
