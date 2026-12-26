"""The Usage page's "Budget this month" for all apps (task 87)."""
from datetime import date, datetime
from decimal import Decimal

import pytest

from tests.helpers import queries_of, run_sql, running_gateway, save_provider, sign_up

NOW = datetime(2026, 12, 21, 12, 0).astimezone()
TODAY = NOW.date()
TEN_DAYS_AGO = date(2026, 12, 11)


@pytest.fixture
async def admin(engine, key_secret):
    async with running_gateway() as running:
        running.app.state.clock.now = lambda: NOW
        running.app.state.clock.today = lambda: TODAY
        await sign_up(running)
        yield running


async def _app(engine, name, *, deleted=False):
    query = "INSERT INTO apps (name, is_deleted) VALUES (:n, :d) RETURNING id"
    return await run_sql(engine, query, n=name, d=deleted)


async def _budget(engine, app_id, provider="openai", *, monthly=50, alert=None, months=((TEN_DAYS_AGO, 50, 0, 0),)):
    """A budget with these months: (first day, added, spent, reserved)."""
    async with engine.begin() as connection:
        provider_id = await save_provider(connection, provider)
    budget_id = await run_sql(
        engine,
        "INSERT INTO budgets (app_id, ai_provider_id, monthly_amount, alert_below_amount)"
        " VALUES (:a, :p, :m, :al) RETURNING id",
        a=app_id,
        p=provider_id,
        m=monthly,
        al=alert,
    )
    for starts_on, added, spent, reserved in months:
        await run_sql(
            engine,
            "INSERT INTO budget_months (budget_id, month_starts_on, added_amount, spent_amount, reserved_amount)"
            " VALUES (:b, :s, :a, :sp, :r)",
            b=budget_id,
            s=starts_on,
            a=Decimal(added),
            sp=Decimal(spent),
            r=Decimal(reserved),
        )


async def _bars(browser, **asked):
    answer = await browser.get("/api/usage/budgets", params=asked)
    assert answer.status_code == 200, answer.text
    return answer.json()


async def test_a_bar_has_the_money_of_the_apps_budgets_section_and_the_day_it_runs_out(admin, engine):
    app_id = await _app(engine, "Pilot")
    # $22 spent in 11 days, today counted: $2 a day, so the $30 left last 15 days.
    await _budget(engine, app_id, alert=5, months=[(TEN_DAYS_AGO, 52, 22, 1)])

    [bar] = (await _bars(admin))["budgets"]

    assert bar == {
        "app": {"id": app_id, "name": "Pilot"},
        "provider": "openai",
        "monthly_amount": "50.00",
        "spent": "22.00",
        "reserved": "1.00",
        "left": "30.00",
        "alert_amount": "5.00",
        "runs_out_on": "2027-01-05",
        "next_top_up_on": "2027-01-11",
    }
    [budget] = (await admin.get(f"/api/apps/{app_id}")).json()["budgets"]
    on_its_page = (budget["left"], budget["reserved"], budget["months"][0]["spent"])
    assert (bar["left"], bar["reserved"], bar["spent"]) == on_its_page


async def test_nothing_left_comes_first_then_the_run_out_day_then_the_smallest_share_left(admin, engine):
    for name, spent in [("Unused", 0), ("Slow", 1), ("Fast", 45), ("Middle", 30), ("Empty", 50)]:
        await _budget(engine, await _app(engine, name), months=[(TEN_DAYS_AGO, 50, spent, 0)])
    # Its month began today, so there's no day to go by, and almost nothing is left.
    await _budget(engine, await _app(engine, "Low"), months=[(TODAY, 50, 49, 0)])
    await _budget(engine, await _app(engine, "Gone", deleted=True), months=[(TEN_DAYS_AGO, 50, 49, 0)])
    await _budget(engine, await _app(engine, "No budget"), monthly=0, months=[(TEN_DAYS_AGO, 0, 0, 0)])

    bars = await _bars(admin)

    # Slow's money outlasts its top-up, so it doesn't run out.
    assert [(bar["app"]["name"], bar["runs_out_on"]) for bar in bars["budgets"]] == [
        ("Empty", "2026-12-21"),
        ("Fast", "2026-12-22"),
        ("Middle", "2026-12-28"),
        ("Low", None),
        ("Slow", "2028-06-12"),
        ("Unused", None),
    ]
    assert bars["more"] is False


async def test_from_a_months_second_day_both_days_count(admin, engine):
    # $10 spent yesterday and $10 today, so $30 lasts 3 days.
    await _budget(engine, await _app(engine, "Pilot"), months=[(date(2026, 12, 20), 50, 20, 0)])

    [bar] = (await _bars(admin))["budgets"]

    assert bar["runs_out_on"] == "2026-12-24"


async def test_a_stopped_budget_with_nothing_left_is_first(admin, engine):
    await _budget(engine, await _app(engine, "Aardvark"))
    # Three months used up, and then no top-up: nothing was sent, so it stopped.
    await _budget(engine, await _app(engine, "Stopped"), months=[(date(2026, month, 1), 50, 50, 0) for month in (8, 9, 10)])

    bars = (await _bars(admin))["budgets"]

    assert [(bar["app"]["name"], bar["next_top_up_on"]) for bar in bars] == [
        ("Stopped", None),
        ("Aardvark", "2027-01-11"),
    ]


async def test_a_0_budget_past_its_month_still_says_when_the_rest_runs_out(admin, engine):
    # $20 spent in the 51 days since 1 November, and $30 left: 76 more days.
    await _budget(engine, await _app(engine, "Pilot"), monthly=0, months=[(date(2026, 11, 1), 50, 20, 0)])

    [bar] = (await _bars(admin))["budgets"]

    assert (bar["left"], bar["spent"], bar["runs_out_on"], bar["next_top_up_on"]) == (
        "30.00",
        "0.00",
        "2027-03-07",
        None,
    )


async def test_a_month_that_began_today_has_no_day_yet(admin, engine):
    await _budget(engine, await _app(engine, "Pilot"), months=[(TODAY, 50, 20, 0)])

    [bar] = (await _bars(admin))["budgets"]

    assert bar["runs_out_on"] is None


async def test_a_due_top_up_is_added_first(admin, engine):
    # Spent from on 15 November, so December's month is due.
    app_id = await _app(engine, "Pilot")
    await _budget(engine, app_id, months=[(date(2026, 11, 15), 50, 20, 0)])

    [bar] = (await _bars(admin))["budgets"]

    assert (bar["left"], bar["spent"], bar["next_top_up_on"]) == ("80.00", "0.00", "2027-01-15")


async def test_a_stopped_budget_shows_what_is_left_and_no_dates(admin, engine):
    # Never used, and more than three months old.
    await _budget(engine, await _app(engine, "Pilot"), months=[(date(2026, 8, 1), 50, 0, 0)])
    await run_sql(engine, "UPDATE budget_months SET spent_amount = 20 WHERE month_starts_on < '2026-09-01'")

    bars = (await _bars(admin))["budgets"]

    assert [(bar["spent"], bar["runs_out_on"], bar["next_top_up_on"]) for bar in bars] == [("0.00", None, None)]


async def test_shows_12_and_says_there_are_more(admin, engine):
    for number in range(13):
        await _budget(engine, await _app(engine, f"App {number:02}"))

    first, all_of_them = await _bars(admin), await _bars(admin, show=62)

    assert (len(first["budgets"]), first["more"]) == (12, True)
    assert (len(all_of_them["budgets"]), all_of_them["more"]) == (13, False)


async def test_more_apps_take_no_more_queries(admin, engine):
    await _budget(engine, await _app(engine, "Pilot"))
    one = len(await queries_of(admin, _bars))
    for number in range(5):
        await _budget(engine, await _app(engine, f"App {number}"))

    assert len(await queries_of(admin, _bars)) == one


async def test_needs_a_login(admin):
    admin.cookies.clear()

    assert (await admin.get("/api/usage/budgets")).status_code == 401
