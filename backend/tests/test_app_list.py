"""Tasks 53, 138, 148, 150 and 178: the list of apps on the Apps page, its search box, its order, 50 at a time, and the
list kept to the Live map's "other busy apps"."""
from contextlib import asynccontextmanager
from datetime import date, datetime, timedelta
from decimal import Decimal
from itertools import product

from cryptography.fernet import Fernet
import pytest
from sqlalchemy import make_url, select, text

from app.core.text import money_text
from app.models import Budget
from app.services.app_budgets import set_budgets
from app.services.app_list import list_apps
from app.services.top_ups import _find_due_budgets, bring_budget_up_to_date
from tests.conftest import TEST_DATABASE_URL
from tests.helpers import (
    StoppedClock,
    add_request,
    local,
    make_settings,
    queries_of,
    query_rows,
    refusal_of,
    run_sql,
    running_gateway,
    save_key,
    sign_up,
    viewer_of,
)

TODAY = date(2026, 12, 23)
NOW = datetime(2026, 12, 23, 12, 0).astimezone()
PROVIDERS = ("openai", "anthropic", "northwind")


@pytest.fixture
async def admin(engine, key_secret):
    """Raj's browser. He signed up first, so he's the admin."""
    async with running_gateway(make_settings(test_today=TODAY)) as running:
        # Stands still, or before 11:00 the requests of "an hour before NOW" would still be to come.
        running.app.state.clock = StoppedClock(NOW)
        await sign_up(running)
        yield running


async def _add_app(engine, name, *, added=NOW, deleted=False):
    return await run_sql(
        engine,
        "INSERT INTO apps (name, is_deleted, created_at) VALUES (:n, :d, :a) RETURNING id",
        n=name,
        d=deleted,
        a=added,
    )


async def _add_key(engine, app_id, key=None, *, cancelled=False):
    return await save_key(engine, app_id, key or f"gw_8f3k of app {app_id}", cancelled=cancelled)


async def _add_budget(engine, app_id, provider="openai", *, monthly="50", months=((TODAY, "0"),)):
    """A budget with these months, each (the day it starts, what was spent in it)."""
    budget_id = await run_sql(
        engine,
        "INSERT INTO budgets (app_id, ai_provider_id, monthly_amount)"
        " VALUES (:a, (SELECT id FROM ai_providers WHERE name = :c), :m) RETURNING id",
        a=app_id,
        c=provider,
        m=Decimal(monthly),
    )
    return [
        await run_sql(
            engine,
            "INSERT INTO budget_months (budget_id, month_starts_on, added_amount, spent_amount)"
            " VALUES (:b, :s, 50, :p) RETURNING id",
            b=budget_id,
            s=starts_on,
            p=Decimal(spent),
        )
        for starts_on, spent in months
    ]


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
        developer = await run_sql(engine, "INSERT INTO developers (name, email) VALUES ('X', :e) RETURNING id", e=email)
        await run_sql(
            engine, "INSERT INTO app_developers (app_id, developer_id) VALUES (:a, :d)", a=app_id, d=developer
        )
    old_key = await _add_key(engine, app_id, "gw_oldkAAAAAAAA", cancelled=True)
    key = await _add_key(engine, app_id)
    last_month = TODAY - timedelta(days=40)
    for provider, spent in zip(PROVIDERS, ("1.50", "0.0000008", "2"), strict=True):
        months = await _add_budget(engine, app_id, provider, months=[(last_month, "7"), (TODAY, spent)])
    last_used = NOW - timedelta(days=2)
    await add_request(engine, old_key, last_used, month_id=months[1])
    await add_request(engine, key, NOW - timedelta(days=6), month_id=months[1])
    await add_request(engine, key, NOW - timedelta(days=1))  # refused: counted, but not a use
    await add_request(engine, key, NOW - timedelta(days=9), month_id=months[0])

    row = (await _list(admin))["apps"][0]

    assert datetime.fromisoformat(row.pop("last_used")) == last_used
    assert row == {
        "id": app_id,
        "name": "Pilot",
        "status": "active",
        "key_state": "working",
        "key_start": "gw_8f3k…",
        "developers": 2,
        "found_by_developers": [],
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
            "found_by_developers": [],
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
    ],
)
async def test_an_app_is_unused_3_months_after_its_last_use_or_its_adding(admin, engine, added, used, status):
    app_id = await _add_app(engine, "Pilot", added=added.astimezone())
    if used:
        key = await _add_key(engine, app_id)
        [month] = await _add_budget(engine, app_id, monthly="0")
        await add_request(engine, key, used.astimezone(), month_id=month)

    assert (await _rows(admin))["Pilot"]["status"] == status


async def test_refused_requests_do_not_keep_an_app_in_use(admin, engine):
    app_id = await _add_app(engine, "Pilot", added=datetime(2026, 1, 1).astimezone())
    await add_request(engine, await _add_key(engine, app_id), NOW)

    row = (await _rows(admin))["Pilot"]

    assert (row["status"], row["requests_7d"], row["last_used"]) == ("unused", 1, None)


async def test_a_viewer_gets_the_same_list(admin, engine):
    await _add_key(engine, await _add_app(engine, "Pilot"))
    async with viewer_of(admin, engine) as viewer:

        assert await _list(viewer) == await _list(admin)


async def _add_developer(engine, app_id, name, email):
    developer = await run_sql(
        engine,
        "INSERT INTO developers (name, email) VALUES (:n, :e) ON CONFLICT (lower(email)) DO UPDATE SET name = :n"
        " RETURNING id",
        n=name,
        e=email,
    )
    await run_sql(engine, "INSERT INTO app_developers (app_id, developer_id) VALUES (:a, :d)", a=app_id, d=developer)


async def _search(browser, search, **more):
    answer = await browser.post("/api/apps/search", json={"search": search, **more})
    assert answer.status_code == 200
    return answer.json()


async def _found(browser, search):
    return [app["name"] for app in (await _search(browser, search))["apps"]]


async def test_a_developers_name_or_email_finds_all_their_apps(admin, engine):
    for name, email in (("Zebra", "ravi@acme.in"), ("Pilot", "Ravi@Acme.in"), ("Other", "lea@example.com")):
        await _add_developer(engine, await _add_app(engine, name), "Ravi Kumar" if "avi" in email else "Lea", email)

    assert await _found(admin, "ravi@acme") == ["Pilot", "Zebra"]
    assert await _found(admin, "  KUMAR ") == ["Pilot", "Zebra"]
    assert await _found(admin, "eBr") == ["Zebra"]


async def test_an_app_that_matches_in_several_ways_is_one_row(admin, engine):
    app_id = await _add_app(engine, "Sam's app")
    for email in ("sam@example.com", "samira@example.com"):
        await _add_developer(engine, app_id, "Sam", email)
    await _add_budget(engine, app_id)

    found = await _search(admin, "sam")

    assert found["more"] is False
    assert [(app["name"], app["developers"]) for app in found["apps"]] == [("Sam's app", 2)]


async def test_a_developer_taken_off_an_app_does_not_find_it(admin, engine):
    app_id = await _add_app(engine, "Pilot")
    await _add_developer(engine, app_id, "Sam", "sam@example.com")
    await run_sql(engine, "DELETE FROM app_developers WHERE app_id = :a", a=app_id)

    assert await _found(admin, "sam@example.com") == []


@pytest.mark.parametrize(
    ("search", "found"),
    [("%", ["100% sure"]), ("_", ["under_score"]), ("\\", ["back\\slash"]), ("0% S", ["100% sure"])],
)
async def test_percent_underscore_and_backslash_are_plain_characters(admin, engine, search, found):
    for name in ("100% sure", "under_score", "back\\slash", "Plain"):
        await _add_app(engine, name)

    assert await _found(admin, search) == found


@pytest.mark.parametrize("search", ["", "   "])
async def test_an_empty_search_is_no_search(admin, engine, search):
    await _add_app(engine, "Pilot")

    assert await _search(admin, search) == await _list(admin)


async def test_a_search_that_finds_nothing(admin, engine):
    await _add_app(engine, "Pilot")

    assert await _search(admin, "nothing") == {"price_list": "real", "apps": [], "more": False}


@pytest.mark.parametrize(
    ("body", "message"),
    [
        ({"search": "x" * 255}, "search must be at most 254 characters"),
        ({"after": 0}, "after: Input should be greater than or equal to 1"),
        ({"after": 2**31}, "after: Input should be less than or equal to 2147483647"),
    ],
)
async def test_a_field_that_breaks_a_rule_is_refused(admin, body, message):
    assert refusal_of(await admin.post("/api/apps/search", json=body)) == (400, "bad_request", message)


async def test_a_viewer_can_search(admin, engine):
    await _add_app(engine, "Pilot")
    async with viewer_of(admin, engine) as viewer:

        assert await _found(viewer, "pil") == ["Pilot"]


@pytest.mark.parametrize("search", ["secretPART", "key:secretPART", "key:gw_secretPART123456"])
async def test_typing_part_of_a_key_in_the_box_finds_no_key_and_is_no_look(admin, engine, search):
    await _add_key(engine, await _add_app(engine, "Pilot"), "gw_secretPART123456")

    assert await _found(admin, search) == []
    async with viewer_of(admin, engine) as viewer:
        assert await _found(viewer, search) == []
    assert await query_rows(engine, "SELECT id FROM audit_records WHERE action = 'key_looked_at'") == []


@pytest.mark.parametrize(
    ("search", "found"),
    [
        ("name:pil", ["Pilot", "Old pilot"]),
        ("name:ravi", ["Survey chat"]),  # a developer's name too
        ("name:kumar", ["Survey chat"]),
        ('name:"ravi kumar"', ["Survey chat"]),
        ("NAME: Lea", ["Pilot", "Old pilot"]),
        ("name:acme", []),  # not a developer's email
        ("name:sam", []),  # taken off the app
        ("kumar", ["Survey chat"]),  # a second name alone
        ("email:ravi@", ["Survey chat"]),
        ("email:ACME.in", ["Survey chat"]),
        ("email:kumar", []),  # not the name
        ("email:sam", []),  # taken off the app
        ("people:kumar", ["Survey chat"]),
        ("people:acme.in", ["Survey chat"]),
        ("people:pilot", []),  # not the app's name
        ("people:sam", []),  # taken off the app
        ("key:8f3k", []),  # keys are only searched on Enter
        ("KEY: 8f3k", []),
        ("key:pilot", []),  # not the app's name either
        ("key:", ["Forgotten", "Pilot", "Survey chat", "Old pilot"]),
        ("developer:ravi", ["Survey chat"]),
        ("developer:ACME.in", ["Survey chat"]),
        ("developer:pilot", []),  # not the app's name
        ("developer:lea", ["Pilot", "Old pilot"]),
        ("developer:sam", []),  # taken off the app
        ("developer:lea status:active", ["Pilot"]),
        ("developer:lea old", ["Old pilot"]),
        ('name:"survey chat"', ["Survey chat"]),
        ("status:active", ["Pilot", "Survey chat"]),
        ("status:ACT", ["Pilot", "Survey chat"]),
        ("status:unused", ["Forgotten"]),
        ("status:deleted", ["Old pilot"]),
        ("status:used", []),  # from the word's start
        ("status:nonsense", []),
        ("status:active status:unused", []),
        ("status:", ["Forgotten", "Pilot", "Survey chat", "Old pilot"]),
        ("team:red", []),
    ],
)
async def test_a_search_by_field_looks_only_there_and_every_part_has_to_fit(admin, engine, search, found):
    survey, pilot = await _add_app(engine, "Survey chat"), await _add_app(engine, "Pilot")
    old = await _add_app(engine, "Old pilot", deleted=True)
    await _add_app(engine, "Forgotten", added=datetime(2026, 1, 1).astimezone())
    await _add_developer(engine, survey, "Ravi Kumar", "ravi@acme.in")
    for app_id in (pilot, old):
        await _add_developer(engine, app_id, "Lea", "lea@example.com")
    await _add_developer(engine, pilot, "Sam", "sam@example.com")
    await run_sql(
        engine,
        "DELETE FROM app_developers WHERE developer_id = (SELECT id FROM developers WHERE name = 'Sam')",
    )

    assert await _found(admin, search) == found


async def _found_by(browser, search, **more):
    """Each found app with the developers its row names."""
    return {app["name"]: app["found_by_developers"] for app in (await _search(browser, search, **more))["apps"]}


@pytest.mark.parametrize(
    ("search", "named"),
    [
        ("omar", ["Omar Farouk", "omar Garcia"]),  # every matched one, once, and not Lea
        ("farouk", ["Omar Farouk"]),
        ("name:farouk", ["Omar Farouk"]),
        ("developer:farouk", ["Omar Farouk"]),
        ("people:farouk", ["Omar Farouk"]),
        ("email:of@", ["Omar Farouk"]),  # by the email alone, shown by name
        ("of@acme", ["Omar Farouk"]),
        ("developer:omar people:farouk email:of@", ["Omar Farouk", "omar Garcia"]),
        ("name:assistant", []),  # in the app's own name
        ("assistant", []),
        ("developer:assistant", ["Ann Assistant"]),  # asked for by developer: it's said even so
        ("email:assistant", ["Ann Assistant"]),
        ("name:assistant developer:lea", ["Lea"]),
        ("status:active", []),
    ],
)
async def test_each_row_names_the_developers_it_was_found_by(admin, engine, search, named):
    app_id = await _add_app(engine, "Admissions assistant")
    for name, email in (
        ("Omar Farouk", "of@acme.in"),
        ("omar Garcia", "garcia@acme.in"),
        ("Lea", "lea@example.com"),
        ("Ann Assistant", "assistant@example.com"),
    ):
        await _add_developer(engine, app_id, name, email)

    assert await _found_by(admin, search) == {"Admissions assistant": named}


async def test_a_developer_taken_off_is_not_named(admin, engine):
    app_id = await _add_app(engine, "Pilot")
    for name, email in (("Omar Farouk", "of@acme.in"), ("Omar Garcia", "og@acme.in")):
        await _add_developer(engine, app_id, name, email)
    await run_sql(engine, "DELETE FROM app_developers WHERE developer_id = (SELECT max(id) FROM developers)")

    assert await _found_by(admin, "omar") == {"Pilot": ["Omar Farouk"]}


async def test_no_developer_is_named_without_a_search(admin, engine):
    app_id = await _add_app(engine, "Pilot")
    await _add_developer(engine, app_id, "Omar", "omar@acme.in")
    await _add_key(engine, app_id)

    assert [app["found_by_developers"] for app in (await _list(admin))["apps"]] == [[]]
    by_key = (await admin.post("/api/keys/search", json={"part": "8f3k"})).json()
    assert [app["found_by_developers"] for app in by_key["apps"]] == [[]]


async def test_load_more_names_the_developers_too(admin, engine):
    await _add_many(engine, 51)
    await run_sql(engine, "INSERT INTO developers (name, email) VALUES ('Sam', 'sam@example.com')")
    await run_sql(engine, "INSERT INTO app_developers (app_id, developer_id) SELECT id, 1 FROM apps")

    assert await _found_by(admin, "sam", after=await _id_of(engine, "app 050")) == {"app 051": ["Sam"]}


def _day(day, hour=12, minute=0):
    return local(day.year, day.month, day.day, hour, minute)


async def _names_of(admin, today, search=""):
    """The list as it is on the day `today`: each app's name and status."""
    listed = await list_apps(admin.app.state.session_factory, _day(today), today, search, None)
    return {app["name"]: app["status"] for app in listed["apps"]}


@pytest.mark.parametrize(
    ("today", "first_in_use"),
    [
        (TODAY, date(2026, 9, 24)),
        # 3 months after 28, 29 and 30 November is the last day of February.
        (date(2027, 2, 27), date(2026, 11, 28)),
        (date(2027, 2, 28), date(2026, 12, 1)),
        (date(2027, 3, 1), date(2026, 12, 2)),
        (date(2028, 2, 28), date(2027, 11, 29)),
        (date(2028, 2, 29), date(2027, 12, 1)),
        (date(2027, 4, 29), date(2027, 1, 30)),
        (date(2027, 4, 30), date(2027, 2, 1)),  # 3 months after 31 January too
        (date(2027, 5, 31), date(2027, 3, 1)),
    ],
)
async def test_status_unused_finds_the_apps_whose_row_says_so_also_at_a_months_ends(admin, engine, today, first_in_use):
    last_unused = first_in_use - timedelta(days=1)
    # Never used: the day it was added counts.
    await _add_app(engine, "Added before", added=_day(last_unused, 23, 59))
    await _add_app(engine, "Added since", added=_day(first_in_use, 0, 0))
    # Used, through a cancelled key: only the last use counts.
    for name, used in (("Used before", _day(last_unused, 23, 59)), ("Used since", _day(first_in_use, 0, 0))):
        app_id = await _add_app(engine, name, added=_day(date(2026, 1, 1)))
        [month] = await _add_budget(engine, app_id, monthly="0")
        await add_request(engine, await _add_key(engine, app_id, cancelled=True), used, month_id=month)
        await _add_key(engine, app_id, f"gw_new of app {app_id}")
    # A refused request is no use.
    refused = await _add_app(engine, "Refused since", added=_day(date(2026, 1, 1)))
    await add_request(engine, await _add_key(engine, refused), _day(today))
    await _add_app(engine, "Deleted", added=_day(date(2026, 1, 1)), deleted=True)

    rows = await _names_of(admin, today)

    unused = {"Added before", "Used before", "Refused since"}
    assert {name for name, status in rows.items() if status == "unused"} == unused
    assert set(await _names_of(admin, today, "status:unused")) == unused
    assert set(await _names_of(admin, today, "status:active")) == {"Added since", "Used since"}


async def test_a_viewer_can_search_by_field_too(admin, engine):
    await _add_app(engine, "Pilot", deleted=True)
    async with viewer_of(admin, engine) as viewer:

        assert await _found(viewer, "status:deleted") == ["Pilot"]


async def test_a_field_search_looks_through_all_apps_and_loads_more_of_what_it_found(admin, engine):
    await _add_many(engine, 60)
    await _add_many(engine, 55, "zulu")
    await run_sql(engine, "UPDATE apps SET created_at = '2026-01-01' WHERE name LIKE 'zulu%'")

    first = await _search(admin, "status:unused")

    assert [app["name"] for app in first["apps"]] == _names(1, 50, "zulu")
    assert first["more"] is True
    assert await _after(admin, first["apps"][-1]["id"], "status:unused") == (_names(51, 55, "zulu"), False)


async def _add_many(engine, count, name="app", *, deleted=False):
    """Apps called "app 001" and on."""
    await run_sql(
        engine,
        "INSERT INTO apps (name, is_deleted)"
        " SELECT :name || ' ' || lpad(n::text, 3, '0'), :deleted FROM generate_series(1, :count) AS n",
        name=name,
        count=count,
        deleted=deleted,
    )


def _names(first, last, name="app"):
    return [f"{name} {n:03}" for n in range(first, last + 1)]


async def _id_of(engine, name):
    return await run_sql(engine, "SELECT id FROM apps WHERE name = :n", n=name)


async def _after(browser, after, search=""):
    """The page behind this app: its names, and whether there's more."""
    if search:
        page = await _search(browser, search, after=after)
    else:
        page = (await browser.get(f"/api/apps?after={after}")).json()
    return [app["name"] for app in page["apps"]], page["more"]


async def test_50_apps_at_a_time_with_deleted_ones_last(admin, engine):
    await _add_many(engine, 60)
    await _add_many(engine, 2, "Aaa gone", deleted=True)

    first = await _list(admin)

    assert [app["name"] for app in first["apps"]] == _names(1, 50)
    assert first["more"] is True
    assert await _after(admin, first["apps"][-1]["id"]) == (_names(51, 60) + _names(1, 2, "Aaa gone"), False)


@pytest.mark.parametrize("count", [50, 51])
async def test_there_is_more_only_past_the_50th(admin, engine, count):
    await _add_many(engine, count)

    assert (await _list(admin))["more"] is (count == 51)


async def test_a_search_looks_through_all_apps_and_loads_more_of_what_it_found(admin, engine):
    await _add_many(engine, 60)
    await _add_many(engine, 55, "zulu")

    first = await _search(admin, "ZULU")

    assert [app["name"] for app in first["apps"]] == _names(1, 50, "zulu")
    assert first["more"] is True
    assert await _after(admin, first["apps"][-1]["id"], "zulu") == (_names(51, 55, "zulu"), False)


@pytest.mark.parametrize(
    ("change", "left"),
    [
        # Renamed to something the search doesn't find: still after its new name.
        ("name = 'app 050 x'", _names(51, 60)),
        # Moved down the list: it goes on from there.
        ("name = 'app 055 x'", _names(56, 60)),
        # Deleted apps come last, so what's left behind it is among them.
        ("is_deleted = true", []),
    ],
)
async def test_load_more_behind_an_app_that_changed_meanwhile(admin, engine, change, left):
    await _add_many(engine, 60)
    last = await _id_of(engine, "app 050")
    await run_sql(engine, f"UPDATE apps SET {change} WHERE id = :a", a=last)

    assert await _after(admin, last) == (left, False)


async def test_load_more_behind_an_app_that_no_longer_matches_the_search(admin, engine):
    await _add_many(engine, 60)
    await run_sql(engine, "INSERT INTO developers (name, email) VALUES ('Sam', 'sam@example.com')")
    await run_sql(engine, "INSERT INTO app_developers (app_id, developer_id) SELECT id, 1 FROM apps")
    last = await _id_of(engine, "app 050")
    await run_sql(engine, "DELETE FROM app_developers WHERE app_id = :a", a=last)

    assert await _after(admin, last, "sam") == (_names(51, 60), False)


async def test_load_more_behind_an_app_that_is_not_there(admin, engine):
    await _add_many(engine, 3)

    assert await _after(admin, 999) == ([], False)


NEVER = -99  # older than any use
# What each app of _add_different_apps has, by its number. Several apps share each value.
VALUES = {
    "developers": lambda n: n % 3,
    "requests": lambda n: n % 4,
    "spent": lambda n: n % 5,
    "last_used": lambda n: -(n % 7) if n % 4 else NEVER,  # days from now
}


async def _add_different_apps(engine, count):
    """Apps called "app 001" and on, with the VALUES of their numbers, and a deleted one that has the most of all."""
    await run_sql(engine, "INSERT INTO developers (name, email) SELECT 'D', n || '@acme.in' FROM generate_series(1, 9) n")
    for n in range(1, count + 1):
        app_id = await _add_app(engine, f"app {n:03}")
        await _fill_app(engine, app_id, *(value(n) for value in VALUES.values()))
    await _fill_app(engine, await _add_app(engine, "Aaa gone", deleted=True), 9, 9, 9, -0.1)


async def _fill_app(engine, app_id, developers, requests, spent, last_used):
    await run_sql(
        engine,
        "INSERT INTO app_developers (app_id, developer_id) SELECT :a, id FROM developers ORDER BY id LIMIT :n",
        a=app_id,
        n=developers,
    )
    # More was spent last month, which doesn't count.
    months = [(TODAY - timedelta(days=30), 40 - spent), (TODAY, spent)]
    for provider in ("openai", "northwind"):
        month_ids = await _add_budget(engine, app_id, provider, months=months)
    if not requests:
        return
    old_key, key = await _add_key(engine, app_id, cancelled=True), await _add_key(engine, app_id, f"gw_new {app_id}")
    # The last use through the cancelled key, then refused requests, which are counted but no use.
    await add_request(engine, old_key, NOW + timedelta(days=last_used), month_id=month_ids[0])
    for _ in range(requests - 1):
        await add_request(engine, key, NOW)


async def _all_pages(browser, by, search=""):
    """Every row of the list in this order, 50 at a time."""
    rows, more = [], True
    while more:
        after = rows[-1]["id"] if rows else None
        if search:
            answer = await browser.post(f"/api/apps/search?{by}", json={"search": search, "after": after})
        else:
            answer = await browser.get(f"/api/apps?{by}" + (f"&after={after}" if after else ""))
        assert answer.status_code == 200
        page = answer.json()
        rows, more = rows + page["apps"], page["more"]
    return rows


@pytest.mark.parametrize("order", ["asc", "desc"])
@pytest.mark.parametrize("sort", VALUES)
async def test_each_column_sorts_all_apps_both_ways_and_load_more_goes_on(admin, engine, sort, order):
    await _add_different_apps(engine, 60)
    turned = -1 if order == "desc" else 1

    rows = await _all_pages(admin, f"sort={sort}&order={order}")

    assert [row["name"] for row in rows] == [
        *(f"app {n:03}" for n in sorted(range(1, 61), key=lambda n: (turned * VALUES[sort](n), n))),  # equal ones by name
        "Aaa gone",
    ]
    # And that's the order of what the rows show.
    shown = [
        {
            "developers": row["developers"],
            "requests": row["requests_7d"],
            "spent": Decimal(row["spent"]),
            "last_used": row["last_used"] or "",
        }[sort]
        for row in rows[:-1]
    ]
    assert shown == sorted(shown, reverse=order == "desc")


async def test_the_names_turn_round_with_deleted_ones_still_last(admin, engine):
    await _add_many(engine, 60)
    await _add_many(engine, 2, "zulu", deleted=True)

    rows = await _all_pages(admin, "sort=name&order=desc")

    assert [row["name"] for row in rows] == _names(1, 60)[::-1] + _names(1, 2, "zulu")[::-1]


async def test_a_search_keeps_the_order_over_all_it_found(admin, engine):
    await _add_different_apps(engine, 60)
    await _fill_app(engine, await _add_app(engine, "Pilot"), 3, 4, 9, -1)

    rows = await _all_pages(admin, "sort=spent&order=desc", "app status:active")

    assert [row["name"] for row in rows] == [f"app {n:03}" for n in sorted(range(1, 61), key=lambda n: (-(n % 5), n))]


async def test_spending_is_sorted_after_the_top_ups_that_are_due(admin, engine):
    """An app whose month is over has spent nothing in the new one."""
    await _add_many(engine, 51)
    due, little = await _id_of(engine, "app 001"), await _id_of(engine, "app 051")
    await _add_budget(engine, due, months=[(date(2026, 11, 20), "40")])
    await _add_budget(engine, little, months=[(TODAY, "1")])

    rows = (await admin.get("/api/apps?sort=spent&order=desc")).json()["apps"]

    assert [(row["name"], row["spent"]) for row in rows[:2]] == [("app 051", "1.00"), ("app 001", "0.00")]


@pytest.mark.parametrize("wrong", ["sort=status", "sort=", "order=up", "sort=spent&order="])
async def test_an_order_that_is_not_there_is_refused(admin, wrong):
    for answer in (await admin.get(f"/api/apps?{wrong}"), await admin.post(f"/api/apps/search?{wrong}", json={})):
        assert answer.status_code == 400
        assert answer.json()["error"]["type"] == "bad_request"


async def test_the_key_search_gives_the_rows_of_the_matched_apps_also_ones_not_loaded(admin, engine):
    await _add_many(engine, 60)
    await _add_many(engine, 1, "Aaa gone", deleted=True)
    for name in ("app 060", "Aaa gone 001", "app 002"):
        await _add_key(engine, await _id_of(engine, name), f"gw_sharedpart {name}")

    answer = (await admin.post("/api/keys/search", json={"part": "sharedpart"})).json()

    assert [app["name"] for app in answer["apps"]] == ["app 002", "app 060", "Aaa gone 001"]
    last_page = (await admin.get(f"/api/apps?after={await _id_of(engine, 'app 050')}")).json()
    assert answer["apps"][1] == next(app for app in last_page["apps"] if app["name"] == "app 060")


async def test_the_key_search_brings_the_budgets_of_what_it_shows_up_to_date(admin, engine):
    app_id = await _add_app(engine, "Pilot")
    await _add_budget(engine, app_id, months=[(date(2026, 11, 20), "12")])
    await _add_key(engine, app_id)

    answer = await admin.post("/api/keys/search", json={"part": "8f3k"})

    assert [app["spent"] for app in answer.json()["apps"]] == ["0.00"]


async def test_the_demo_price_list_is_named(engine, key_secret):
    async with running_gateway(make_settings(price_list="demo")) as running:
        await sign_up(running)

        assert (await _list(running))["price_list"] == "demo"


async def _months(engine, app_id):
    query = (
        "SELECT month_starts_on FROM budget_months m JOIN budgets b ON b.id = budget_id"
        " WHERE app_id = :a ORDER BY month_starts_on"
    )
    async with engine.connect() as conn:
        return list(await conn.scalars(text(query), {"a": app_id}))


async def test_spent_this_month_starts_again_for_an_app_not_used_since_its_top_up_day(admin, engine):
    app_id = await _add_app(engine, "Pilot")
    await _add_budget(engine, app_id, months=[(date(2026, 11, 20), "12")])

    assert (await _rows(admin))["Pilot"]["spent"] == "0.00"
    assert await _months(engine, app_id) == [date(2026, 11, 20), date(2026, 12, 20)]


async def test_only_the_budgets_of_the_apps_shown_are_topped_up(admin, engine):
    await _add_many(engine, 51)
    shown, not_shown = await _id_of(engine, "app 050"), await _id_of(engine, "app 051")
    for app_id in (shown, not_shown):
        await _add_budget(engine, app_id, months=[(date(2026, 11, 20), "12")])

    await _list(admin)

    assert await _months(engine, shown) == [date(2026, 11, 20), date(2026, 12, 20)]
    assert await _months(engine, not_shown) == [date(2026, 11, 20)]
    [row] = (await admin.get(f"/api/apps?after={shown}")).json()["apps"]
    assert row["spent"] == "0.00"
    assert await _months(engine, not_shown) == [date(2026, 11, 20), date(2026, 12, 20)]


async def test_a_deleted_app_is_not_topped_up(admin, engine):
    app_id = await _add_app(engine, "Pilot", deleted=True)
    await _add_budget(engine, app_id, months=[(date(2026, 11, 20), "12")])

    assert (await _rows(admin))["Pilot"]["spent"] == "12.00"
    assert await _months(engine, app_id) == [date(2026, 11, 20)]


async def _add_full_app(engine, name):
    app_id = await _add_app(engine, name)
    [month] = await _add_budget(engine, app_id)
    await add_request(engine, await _add_key(engine, app_id), NOW, month_id=month)


async def _add_stopped_app(engine, name):
    """Two budgets that have stopped: never used, and used once in August."""
    app_id = await _add_app(engine, name)
    months = [(date(2026, month, 1), "0") for month in (8, 9, 10)]
    await _add_budget(engine, app_id, "openai", months=months)
    used = await _add_budget(engine, app_id, "anthropic", months=[*months, (date(2026, 11, 1), "0")])
    await add_request(engine, await _add_key(engine, app_id), datetime(2026, 8, 5).astimezone(), month_id=used[0])
    return app_id


async def test_more_apps_and_stopped_budgets_take_no_more_queries(admin, engine):
    await _add_full_app(engine, "One")
    stopped = await _add_stopped_app(engine, "Stopped")
    for_one_of_each = len(await queries_of(admin, _list))
    for_a_search = len(await queries_of(admin, lambda browser: _search(browser, "o")))
    for_a_field_search = len(await queries_of(admin, lambda browser: _search(browser, "status:active")))
    by_spending = lambda browser: browser.get("/api/apps?sort=spent&order=desc")
    for_a_sort = len(await queries_of(admin, by_spending))

    for name in ("Two", "Three", "Four"):
        await _add_full_app(engine, name)
        await _add_stopped_app(engine, f"Stopped {name}")

    assert len(await queries_of(admin, _list)) == for_one_of_each
    assert len(await queries_of(admin, lambda browser: _search(browser, "o"))) == for_a_search
    assert len(await queries_of(admin, lambda browser: _search(browser, "status:active"))) == for_a_field_search
    assert len(await queries_of(admin, by_spending)) == for_a_sort
    assert await _months(engine, stopped) == [
        date(2026, month, 1) for month in (8, 8, 9, 9, 10, 10, 11)
    ]


async def test_using_the_money_left_in_a_stopped_budget_does_not_have_it_looked_at_again(admin, engine):
    app_id = await _add_app(engine, "Pilot")
    months = [date(2026, month, 1) for month in (8, 9, 10)]
    month_ids = await _add_budget(engine, app_id, months=[(month, "0") for month in months])
    # After 1 Nov, the top-up date that added nothing.
    after_the_stop = datetime(2026, 12, 10).astimezone()
    await add_request(engine, await _add_key(engine, app_id), after_the_stop, month_id=month_ids[-1])

    queries = await queries_of(admin, _list)

    assert not [query for query in queries if "FOR UPDATE" in query]
    assert await _months(engine, app_id) == months


@asynccontextmanager
async def _database_time_zone(admin, engine, zone):
    """Have the gateway's database work in this time zone, as one on another computer could."""
    database = make_url(TEST_DATABASE_URL).database
    await run_sql(engine, f'ALTER DATABASE "{database}" SET timezone = \'{zone}\'')
    try:
        await admin.app.state.engine.dispose()  # only new connections get it
        yield
    finally:
        await run_sql(engine, f'ALTER DATABASE "{database}" RESET timezone')


async def test_the_days_of_a_top_up_are_the_gateways_whatever_the_databases_time_zone(admin, engine):
    app_id = await _add_app(engine, "Pilot")
    months = [date(2026, month, 1) for month in (9, 10, 11)]
    month_ids = await _add_budget(engine, app_id, months=[(month, "0") for month in months])
    # Early on 2 Sep here, so the 3 months end on 2 Dec and December's month is due.
    last_use = datetime(2026, 9, 2, 2, 0).astimezone()
    await add_request(engine, await _add_key(engine, app_id), last_use, month_id=month_ids[0])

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
        await add_request(engine, await _add_key(engine, app_id), used.astimezone(), month_id=month_id)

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
    app_id = await _add_app(engine, name, deleted=deleted)
    spent = ["50"] * (len(months) - 1) + [str(50 - Decimal(left))]
    month_ids = await _add_budget(engine, app_id, monthly=monthly, months=list(zip(months, spent)))
    if use:
        # On the month that was the newest then.
        month_id = month_ids[max(sum(start <= use.date() for start in months) - 1, 0)]
        await add_request(engine, await _add_key(engine, app_id), use.astimezone(), month_id=month_id)
    return app_id, await run_sql(engine, "SELECT id FROM budgets WHERE app_id = :a", a=app_id)


async def _by_the_rule(session_factory, today):
    """Asks bring_budget_up_to_date about every budget, and saves nothing. Gives those that got a month, and those
    that got none because they have stopped."""
    async with session_factory() as session:
        budgets = (await session.scalars(select(Budget))).all()
        states = {budget.id: await bring_budget_up_to_date(session, budget, today) for budget in budgets}
        await session.rollback()
    topped_up = {budget_id for budget_id, state in states.items() if state.months_added}
    return topped_up, {budget_id for budget_id, state in states.items() if state.stopped} - topped_up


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
        await set_budgets(sessions, app_id, {"openai": (Decimal(50), None)}, 1, changed_at)
        cases[budget_id] = ("was $0", *case)
        was_zero.add(budget_id)

    for today in CHECK_DAYS:
        by_the_rule, stopped_by_the_rule = await _by_the_rule(sessions, today)
        async with sessions() as session:
            found, stopped = await _find_due_budgets(session, today)

        assert [cases[i] for i in sorted(set(found) ^ by_the_rule)] == [], today
        assert len(found) == len(by_the_rule)
        assert [cases[i] for i in sorted(stopped ^ stopped_by_the_rule)] == [], today
        assert stopped, today
        # Both answers come up, also among those that were $0.
        assert by_the_rule & was_zero and was_zero - by_the_rule, today


async def _send(engine, name, requests, *, at=None, deleted=False):
    """An app that sent this many requests."""
    app_id = await _add_app(engine, name, deleted=deleted)
    key = await _add_key(engine, app_id)
    for _ in range(requests):
        await add_request(engine, key, at or NOW - timedelta(hours=1))
    return app_id


async def _others(browser, query, search=""):
    """The Apps list behind the line of a map of requests."""
    query = f"measure=requests&{query}"
    if search:
        answer = await browser.post(f"/api/apps/search?others=true&{query}", json={"search": search})
    else:
        answer = await browser.get(f"/api/apps?others=true&{query}")
    assert answer.status_code == 200, answer.json()
    return answer.json()


async def _map(browser, query):
    return (await browser.get(f"/api/live-map?measure=requests&{query}")).json()


async def _busy_and_others(engine):
    """20 apps that are drawn, 3 behind them, and some that the line doesn't stand for."""
    for n in range(1, 21):
        await _send(engine, f"busy {n:02}", 3)
    ids = {name: await _send(engine, name, 1) for name in ("other a", "other b", "other c")}
    await _send(engine, "quiet", 0)
    await _send(engine, "deleted and busy", 9, deleted=True)
    await _send(engine, "last week only", 2, at=NOW - timedelta(days=5))
    return ids


@pytest.mark.parametrize(
    ("query", "others"),
    [
        ("timeframe=day", ["other a", "other b", "other c"]),
        ("timeframe=week", ["last week only", "other a", "other b", "other c"]),
        ("timeframe=custom&from=2026-12-18&to=2026-12-18", []),  # one app, which is one of the 20 busiest then
        ("timeframe=custom&from=2026-12-18&to=2026-12-23", ["last week only", "other a", "other b", "other c"]),
    ],
)
async def test_the_other_busy_apps_are_the_ones_the_map_counts(admin, engine, query, others):
    await _busy_and_others(engine)

    listed = await _others(admin, query)

    assert [app["name"] for app in listed["apps"]] == others
    assert listed["of"] == len(others) == len((await _map(admin, query))["other_apps"])
    assert {app["id"] for app in listed["apps"]} == {app["id"] for app in (await _map(admin, query))["other_apps"]}


async def test_the_app_added_to_the_map_is_not_one_of_the_others(admin, engine):
    ids = await _busy_and_others(engine)
    query = f"timeframe=day&also={ids['other b']}"

    listed = await _others(admin, query)

    assert [app["name"] for app in listed["apps"]] == ["other a", "other c"]
    assert listed["of"] == len((await _map(admin, query))["other_apps"]) == 2


async def test_a_search_narrows_the_other_busy_apps_down(admin, engine):
    ids = await _busy_and_others(engine)
    for app_id in (ids["other c"], await _id_of(engine, "busy 01"), await _id_of(engine, "quiet")):
        await _add_developer(engine, app_id, "Sam", "sam@example.com")

    found = await _others(admin, "timeframe=day", "sam")

    assert [(app["name"], app["found_by_developers"]) for app in found["apps"]] == [("other c", ["Sam"])]
    assert found["of"] == 3  # the line's own number, not the search's
    assert (await _others(admin, "timeframe=day", "busy"))["apps"] == []


async def test_the_other_busy_apps_load_50_at_a_time(admin, engine):
    for n in range(1, 21):
        await _send(engine, f"busy {n:02}", 2)
    for n in range(1, 53):
        await _send(engine, f"other {n:02}", 1)

    first = await _others(admin, "timeframe=day")
    rest = await _others(admin, f"timeframe=day&after={first['apps'][-1]['id']}")

    assert (len(first["apps"]), first["more"], first["of"]) == (50, True, 52)
    assert ([app["name"] for app in rest["apps"]], rest["more"]) == (["other 51", "other 52"], False)


async def test_the_other_busy_apps_are_sorted_too(admin, engine):
    ids = await _busy_and_others(engine)
    for name, spent in (("other a", "2"), ("other b", "1"), ("other c", "3"), ("quiet", "9")):
        await _add_budget(engine, ids.get(name) or await _id_of(engine, name), "anthropic", months=[(TODAY, spent)])

    listed = await _others(admin, "timeframe=day&sort=spent&order=desc")

    assert [app["name"] for app in listed["apps"]] == ["other c", "other a", "other b"]


async def test_more_other_busy_apps_take_no_more_queries(admin, engine):
    await _busy_and_others(engine)
    ask = lambda browser: _others(browser, "timeframe=day")
    before = len(await queries_of(admin, ask))

    for n in range(5):
        await _send(engine, f"more {n}", 1)

    assert len(await queries_of(admin, ask)) == before


async def test_a_viewer_gets_the_other_busy_apps(admin, engine):
    await _busy_and_others(engine)
    async with viewer_of(admin, engine) as viewer:

        assert await _others(viewer, "timeframe=day") == await _others(admin, "timeframe=day")


@pytest.mark.parametrize(
    "query", ["timeframe=year", "timeframe=custom", "timeframe=custom&from=2026-12-23&to=2026-12-01", "also=0"]
)
async def test_a_wrong_map_is_refused(admin, query):
    refused = await admin.get(f"/api/apps?others=true&{query}")

    assert refused.status_code == 400
    assert refused.json()["error"]["type"] == "bad_request"
