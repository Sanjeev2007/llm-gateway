"""Task 53: the list of apps on the Apps page."""
from contextlib import asynccontextmanager
from datetime import date, datetime, timedelta
from decimal import Decimal
from itertools import product

from cryptography.fernet import Fernet
import pytest
from sqlalchemy import event, make_url, select, text

from app.app_budgets import set_budgets
from app.key_lock import lock_key
from app.models import Budget
from app.text import money_text
from app.top_ups import _find_due_budgets, bring_budget_up_to_date
from tests.conftest import TEST_DATABASE_URL
from tests.helpers import another_browser, make_settings, running_gateway, set_person, sign_up

TODAY = date(2026, 12, 23)
NOW = datetime(2026, 12, 23, 12, 0).astimezone()
COMPANIES = ("openai", "anthropic", "northwind")


@pytest.fixture
async def admin(engine, key_secret):
    """Raj's browser. He signed up first, so he's the admin."""
    async with running_gateway(make_settings(test_today=TODAY)) as running:
        await sign_up(running)
        yield running


async def _run(engine, query, **values):
    async with engine.begin() as conn:
        result = await conn.execute(text(query), values)
        return result.scalar() if result.returns_rows else None


async def _add_app(engine, name, *, added=NOW, deleted=False):
    """An app as task 44 leaves it. `added=None` is one from before the audit, without an "app added" record."""
    app_id = await _run(engine, "INSERT INTO apps (name, deleted) VALUES (:n, :d) RETURNING id", n=name, d=deleted)
    if added:
        await _run(
            engine,
            """INSERT INTO audit_records (who, what, app_id, "when") VALUES ('Raj', 'app added', :a, :w)""",
            a=app_id,
            w=added,
        )
    return app_id


async def _add_key(engine, app_id, key="gw_8f3kAAAAAAAA", *, cancelled=False):
    return await _run(
        engine,
        "INSERT INTO keys (key, app_id, cancelled) VALUES (:k, :a, :c) RETURNING id",
        k=lock_key(key),
        a=app_id,
        c=cancelled,
    )


async def _add_budget(engine, app_id, company="openai", *, monthly="50", months=((TODAY, "0"),)):
    """A budget with these months, each (the day it starts, what was spent in it)."""
    budget_id = await _run(
        engine,
        "INSERT INTO budgets (app_id, company, monthly_amount) VALUES (:a, :c, :m) RETURNING id",
        a=app_id,
        c=company,
        m=Decimal(monthly),
    )
    return [
        await _run(
            engine,
            "INSERT INTO budget_months (budget_id, starts_on, added, spent) VALUES (:b, :s, 50, :p) RETURNING id",
            b=budget_id,
            s=starts_on,
            p=Decimal(spent),
        )
        for starts_on, spent in months
    ]


async def _add_request(engine, key_id, sent_at=NOW, *, month_id=None):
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


async def _list(browser):
    answer = await browser.get("/api/apps")
    assert answer.status_code == 200
    return answer.json()


async def _rows(browser):
    return {app["name"]: app for app in (await _list(browser))["apps"]}


async def test_all_apps_show_by_name_with_deleted_ones_last(admin, engine):
    await _add_app(engine, "beta")
    await _add_app(engine, "Aardvark", deleted=True)
    await _add_app(engine, "Alpha")

    listed = await _list(admin)

    assert listed["price_list"] == "real"
    assert [(app["name"], app["status"]) for app in listed["apps"]] == [
        ("Alpha", "active"),
        ("beta", "active"),
        ("Aardvark", "deleted"),
    ]


async def test_an_app_shows_its_key_developers_requests_spending_and_last_use(admin, engine):
    app_id = await _add_app(engine, "Pilot")
    for email in ("sam@example.com", "lea@example.com"):
        developer = await _run(engine, "INSERT INTO developers (name, email) VALUES ('X', :e) RETURNING id", e=email)
        await _run(engine, "INSERT INTO developer_app VALUES (:d, :a)", d=developer, a=app_id)
    old_key = await _add_key(engine, app_id, "gw_oldkAAAAAAAA", cancelled=True)
    key = await _add_key(engine, app_id)
    last_month = TODAY - timedelta(days=40)
    for company, spent in zip(COMPANIES, ("1.50", "0.0000008", "2"), strict=True):
        months = await _add_budget(engine, app_id, company, months=[(last_month, "7"), (TODAY, spent)])
    last_used = NOW - timedelta(days=2)
    await _add_request(engine, old_key, last_used, month_id=months[1])
    await _add_request(engine, key, NOW - timedelta(days=6), month_id=months[1])
    await _add_request(engine, key, NOW - timedelta(days=1))  # refused: counted, but not a use
    await _add_request(engine, key, NOW - timedelta(days=9), month_id=months[0])

    row = (await _list(admin))["apps"][0]

    assert datetime.fromisoformat(row.pop("last_used")) == last_used
    assert row == {
        "id": app_id,
        "name": "Pilot",
        "status": "active",
        "key_state": "working",
        "key_start": "gw_8f3k…",
        "developers": 2,
        "requests_7d": 3,
        "spent": money_text(Decimal("3.5000008")),
    }


async def test_an_app_with_nothing_yet(admin, engine):
    app_id = await _add_app(engine, "Pilot")

    assert (await _list(admin))["apps"] == [
        {
            "id": app_id,
            "name": "Pilot",
            "status": "active",
            "key_state": "none",
            "key_start": None,
            "developers": 0,
            "requests_7d": 0,
            "spent": "0.00",
            "last_used": None,
        }
    ]


async def test_a_cancelled_key_and_one_that_cannot_be_unlocked(admin, engine, monkeypatch):
    await _add_key(engine, await _add_app(engine, "Cancelled"), cancelled=True)
    app_id = await _add_app(engine, "Locked")
    monkeypatch.setenv("GATEWAY_KEY_SECRET", Fernet.generate_key().decode())
    await _add_key(engine, app_id)
    monkeypatch.setenv("GATEWAY_KEY_SECRET", Fernet.generate_key().decode())

    rows = await _rows(admin)

    assert (rows["Cancelled"]["key_state"], rows["Cancelled"]["key_start"]) == ("cancelled", None)
    assert (rows["Locked"]["key_state"], rows["Locked"]["key_start"]) == ("working", None)


@pytest.mark.parametrize(
    ("added", "used", "status"),
    [
        (datetime(2026, 9, 23, 12), None, "unused"),  # 3 months ago to the day
        (datetime(2026, 9, 24, 12), None, "active"),
        (datetime(2026, 1, 1), datetime(2026, 9, 24, 12), "active"),
        (datetime(2026, 1, 1), datetime(2026, 9, 23, 12), "unused"),
        (None, None, "active"),  # no record of when it was added
    ],
)
async def test_an_app_is_unused_3_months_after_its_last_use_or_its_adding(admin, engine, added, used, status):
    app_id = await _add_app(engine, "Pilot", added=added and added.astimezone())
    if used:
        key = await _add_key(engine, app_id)
        [month] = await _add_budget(engine, app_id, monthly="0")
        await _add_request(engine, key, used.astimezone(), month_id=month)

    assert (await _rows(admin))["Pilot"]["status"] == status


async def test_refused_requests_do_not_keep_an_app_in_use(admin, engine):
    app_id = await _add_app(engine, "Pilot", added=datetime(2026, 1, 1).astimezone())
    await _add_request(engine, await _add_key(engine, app_id))

    row = (await _rows(admin))["Pilot"]

    assert (row["status"], row["requests_7d"], row["last_used"]) == ("unused", 1, None)


async def test_a_viewer_gets_the_same_list(admin, engine):
    await _add_key(engine, await _add_app(engine, "Pilot"))
    async with another_browser(admin) as viewer:
        await sign_up(viewer, "Mia", "mia@example.com")
        await set_person(engine, "Mia", "status", "approved")

        assert await _list(viewer) == await _list(admin)


async def test_the_demo_price_list_is_named(engine, key_secret):
    async with running_gateway(make_settings(price_list="demo")) as running:
        await sign_up(running)

        assert (await _list(running))["price_list"] == "demo"


async def _months(engine, app_id):
    query = (
        "SELECT starts_on FROM budget_months m JOIN budgets b ON b.id = budget_id"
        " WHERE app_id = :a ORDER BY starts_on"
    )
    async with engine.connect() as conn:
        return list(await conn.scalars(text(query), {"a": app_id}))


async def test_spent_this_month_starts_again_for_an_app_not_used_since_its_top_up_day(admin, engine):
    app_id = await _add_app(engine, "Pilot")
    await _add_budget(engine, app_id, months=[(date(2026, 11, 20), "12")])

    assert (await _rows(admin))["Pilot"]["spent"] == "0.00"
    assert await _months(engine, app_id) == [date(2026, 11, 20), date(2026, 12, 20)]


async def test_a_deleted_app_is_not_topped_up(admin, engine):
    app_id = await _add_app(engine, "Pilot", deleted=True)
    await _add_budget(engine, app_id, months=[(date(2026, 11, 20), "12")])

    assert (await _rows(admin))["Pilot"]["spent"] == "12.00"
    assert await _months(engine, app_id) == [date(2026, 11, 20)]


async def _queries(admin) -> list[str]:
    """The queries that one opening of the page takes."""
    seen = []

    def keep(_conn, _cursor, statement, *_):
        seen.append(statement)

    database = admin.app.state.engine.sync_engine
    event.listen(database, "before_cursor_execute", keep)
    try:
        await _list(admin)
    finally:
        event.remove(database, "before_cursor_execute", keep)
    return seen


async def _add_full_app(engine, name):
    app_id = await _add_app(engine, name)
    [month] = await _add_budget(engine, app_id)
    await _add_request(engine, await _add_key(engine, app_id), month_id=month)


async def _add_stopped_app(engine, name):
    """Two budgets that have stopped: never used, and used once in August."""
    app_id = await _add_app(engine, name)
    months = [(date(2026, month, 1), "0") for month in (8, 9, 10)]
    await _add_budget(engine, app_id, "openai", months=months)
    used = await _add_budget(engine, app_id, "anthropic", months=[*months, (date(2026, 11, 1), "0")])
    await _add_request(engine, await _add_key(engine, app_id), datetime(2026, 8, 5).astimezone(), month_id=used[0])
    return app_id


async def test_more_apps_and_stopped_budgets_take_no_more_queries(admin, engine):
    await _add_full_app(engine, "One")
    stopped = await _add_stopped_app(engine, "Stopped")
    for_one_of_each = len(await _queries(admin))

    for name in ("Two", "Three", "Four"):
        await _add_full_app(engine, name)
        await _add_stopped_app(engine, f"Stopped {name}")

    assert len(await _queries(admin)) == for_one_of_each
    assert await _months(engine, stopped) == [
        date(2026, month, 1) for month in (8, 8, 9, 9, 10, 10, 11)
    ]


async def test_using_the_money_left_in_a_stopped_budget_does_not_have_it_looked_at_again(admin, engine):
    app_id = await _add_app(engine, "Pilot")
    months = [date(2026, month, 1) for month in (8, 9, 10)]
    month_ids = await _add_budget(engine, app_id, months=[(month, "0") for month in months])
    # After 1 Nov, the top-up date that added nothing.
    after_the_stop = datetime(2026, 12, 10).astimezone()
    await _add_request(engine, await _add_key(engine, app_id), after_the_stop, month_id=month_ids[-1])

    queries = await _queries(admin)

    assert not [query for query in queries if "FOR UPDATE" in query]
    assert await _months(engine, app_id) == months


@asynccontextmanager
async def _database_time_zone(admin, engine, zone):
    """Have the gateway's database work in this time zone, as one on another computer could."""
    database = make_url(TEST_DATABASE_URL).database
    await _run(engine, f'ALTER DATABASE "{database}" SET timezone = \'{zone}\'')
    try:
        await admin.app.state.engine.dispose()  # only new connections get it
        yield
    finally:
        await _run(engine, f'ALTER DATABASE "{database}" RESET timezone')


async def test_the_days_of_a_top_up_are_the_gateways_whatever_the_databases_time_zone(admin, engine):
    app_id = await _add_app(engine, "Pilot")
    months = [date(2026, month, 1) for month in (9, 10, 11)]
    month_ids = await _add_budget(engine, app_id, months=[(month, "0") for month in months])
    # Early on 2 Sep here, so the 3 months end on 2 Dec and December's month is due.
    last_use = datetime(2026, 9, 2, 2, 0).astimezone()
    await _add_request(engine, await _add_key(engine, app_id), last_use, month_id=month_ids[0])

    async with _database_time_zone(admin, engine, "Etc/GMT+12"):
        await _list(admin)

    assert await _months(engine, app_id) == [*months, date(2026, 12, 1)]


@pytest.mark.parametrize(
    ("months", "used", "added"),
    [
        # Used on 5 Oct, so the stop is on 5 Jan: December's month is still due.
        ([date(2026, 9, 1), date(2026, 10, 1), date(2026, 11, 1)], datetime(2026, 10, 5), date(2026, 12, 1)),
        # A request on a top-up day stops exactly 3 months later, so nothing is due.
        ([date(2026, 9, 1), date(2026, 10, 1), date(2026, 11, 1)], datetime(2026, 9, 1), None),
        # Never used, and its 3rd month isn't there yet.
        ([date(2026, 10, 1), date(2026, 11, 1)], None, date(2026, 12, 1)),
    ],
)
async def test_only_a_budget_that_has_not_stopped_gets_its_month(admin, engine, months, used, added):
    app_id = await _add_app(engine, "Pilot")
    month_ids = await _add_budget(engine, app_id, months=[(month, "0") for month in months])
    if used:
        month_id = month_ids[[month.month for month in months].index(used.month)]
        await _add_request(engine, await _add_key(engine, app_id), used.astimezone(), month_id=month_id)

    await _list(admin)

    assert await _months(engine, app_id) == months + ([added] if added else [])


# The day each month of a budget started.
HISTORIES = (
    (date(2026, 11, 15),),
    (date(2026, 8, 31), date(2026, 9, 30), date(2026, 10, 31)),  # set on a 31st
    (date(2026, 10, 31), date(2026, 11, 30)),
    (date(2026, 11, 30),),
    (date(2026, 8, 1), date(2026, 9, 1), date(2026, 10, 1)),
    (date(2026, 7, 1), date(2026, 8, 1), date(2026, 9, 1), date(2026, 11, 15)),  # restarted
    (date(2026, 12, 31),),
)
# When the budget was last used, on both sides of the days that matter.
USES = (
    None,
    datetime(2026, 9, 2, 2, 0),
    datetime(2026, 9, 30, 23, 59),
    datetime(2026, 10, 1, 0, 0),
    datetime(2026, 11, 30, 12, 0),
    datetime(2026, 12, 16, 12, 0),
)
CHECK_DAYS = (
    date(2026, 11, 30),
    TODAY,
    date(2026, 12, 31),
    date(2027, 1, 31),
    date(2027, 2, 28),
    date(2027, 3, 31),
)


async def _add_case(engine, name, months, use, *, monthly="50", deleted=False, left="0"):
    """An app with one budget. `left` is what's left in its newest month. Gives the app's and the budget's ids."""
    app_id = await _add_app(engine, name, added=None, deleted=deleted)
    spent = ["50"] * (len(months) - 1) + [str(50 - Decimal(left))]
    month_ids = await _add_budget(engine, app_id, monthly=monthly, months=list(zip(months, spent)))
    if use:
        # On the month that was the newest then.
        month_id = month_ids[max(sum(start <= use.date() for start in months) - 1, 0)]
        await _add_request(engine, await _add_key(engine, app_id), use.astimezone(), month_id=month_id)
    return app_id, await _run(engine, "SELECT id FROM budgets WHERE app_id = :a", a=app_id)


async def _topped_up_by_the_rule(session_factory, today):
    """Asks bring_budget_up_to_date about every budget, and saves nothing."""
    async with session_factory() as session:
        budgets = (await session.scalars(select(Budget))).all()
        found = {budget.id for budget in budgets if (await bring_budget_up_to_date(session, budget, today)).months_added}
        await session.rollback()
    return found


async def test_the_page_finds_exactly_the_budgets_that_a_request_would_top_up(admin, engine):
    sessions = admin.app.state.session_factory
    cases = {}  # budget id: what it is
    for case in product(HISTORIES, USES, ("50", "0")):
        months, use, monthly = case
        _, budget_id = await _add_case(engine, f"App {len(cases)}", months, use, monthly=monthly)
        cases[budget_id] = case
    for months in HISTORIES:
        _, budget_id = await _add_case(engine, f"App {len(cases)}", months, None, deleted=True)
        cases[budget_id] = months, "deleted"
    # Budgets at $0 that an admin then gives an amount, with and without money left.
    was_zero = set()
    change_days = (date(2026, 10, 10), date(2026, 11, 1), date(2026, 12, 15), TODAY)
    for case in product(HISTORIES, (None, USES[1]), ("0", "5"), change_days):
        months, use, left, changed_on = case
        if changed_on < months[-1]:
            continue
        app_id, budget_id = await _add_case(engine, f"App {len(cases)}", months, use, monthly="0", left=left)
        changed_at = datetime(changed_on.year, changed_on.month, changed_on.day, 12).astimezone()
        await set_budgets(sessions, app_id, {"openai": (Decimal(50), None)}, "Raj", changed_at)
        cases[budget_id] = ("was $0", *case)
        was_zero.add(budget_id)

    for today in CHECK_DAYS:
        by_the_rule = await _topped_up_by_the_rule(sessions, today)
        async with sessions() as session:
            found = await _find_due_budgets(session, today)

        assert [cases[i] for i in sorted(set(found) ^ by_the_rule)] == [], today
        assert len(found) == len(by_the_rule)
        # Both answers come up, also among those that were $0.
        assert by_the_rule & was_zero and was_zero - by_the_rule, today
