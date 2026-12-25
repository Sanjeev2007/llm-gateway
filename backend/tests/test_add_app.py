"""Task 44: an admin adds an app with its developers, budgets and limits."""
import asyncio
from datetime import date, datetime
from decimal import Decimal

import pytest
from sqlalchemy import text

from app.services import apps
from tests.helpers import (
    AUDIT,
    at_once,
    make_settings,
    query_rows,
    running_gateway,
    sign_up,
    viewer_of,
    wait_for_blocked,
)

TODAY = date(2026, 12, 23)
SAM = {"name": "Sam", "email": "sam@example.com"}
LEA = {"name": "Lea", "email": "lea@example.com"}
BUDGETS = [
    {"provider": "openai", "monthly_amount": "50.00", "alert_amount": "10.50"},
    {"provider": "anthropic", "monthly_amount": "20", "alert_amount": None},
    {"provider": "northwind", "monthly_amount": "0", "alert_amount": None},
]
TABLES = ["apps", "developers", "app_developers", "budgets", "budget_months", "audit_records"]
TAKEN = {"error": {"type": "already_taken", "message": "app name already taken"}}


@pytest.fixture
async def admin(engine):
    """Raj's browser. He signed up first, so he's the admin."""
    async with running_gateway(make_settings(test_today=TODAY)) as running:
        await sign_up(running)
        yield running


def _form(name="Pilot", **changes):
    return {"name": name, "developers": [SAM], "budgets": BUDGETS} | changes


async def _add(browser, name="Pilot", **changes):
    return await browser.post("/api/apps", json=_form(name, **changes))


async def _assert_nothing_saved(engine):
    for table in TABLES:
        assert await query_rows(engine, f"SELECT * FROM {table}") == [], table


async def _developers(engine):
    return await query_rows(
        engine,
        "SELECT a.name, d.name, d.email FROM app_developers JOIN developers d ON d.id = developer_id"
        " JOIN apps a ON a.id = app_id ORDER BY a.id, d.id",
    )


async def _change_name(conn, old_name, new_name):
    """What a rename does (task 45)."""
    await conn.execute(text("UPDATE apps SET name = :new WHERE name = :old"), {"new": new_name, "old": old_name})
    await conn.execute(
        text(
            "INSERT INTO audit_records (done_by_id, action, app_id, old_value, new_value)"
            " SELECT 1, 'app_renamed', id, :old, :new FROM apps WHERE name = :new"
        ),
        {"new": new_name, "old": old_name},
    )


async def _add_at_once(admin, *forms, hold):
    """Send forms that all have to wait for `hold`, so that they really overlap."""
    return await at_once(admin.app.state.engine, hold, *(admin.post("/api/apps", json=form) for form in forms))


# --- Everything is saved ---


async def test_app_is_saved_with_its_developers_budgets_and_limits(admin, engine):
    answer = await _add(
        admin, developers=[SAM, LEA], requests_per_minute=10, tokens_per_minute=2000, max_running=1
    )
    assert (answer.status_code, answer.json()) == (200, {"id": 1, "name": "Pilot"})
    assert await query_rows(
        engine,
        "SELECT name, is_deleted, max_requests_per_minute, max_tokens_per_minute, max_running_requests FROM apps",
    ) == [("Pilot", False, 10, 2000, 1)]
    assert sorted(await _developers(engine)) == [
        ("Pilot", "Lea", "lea@example.com"), ("Pilot", "Sam", "sam@example.com"),
    ]
    assert await query_rows(
        engine,
        "SELECT p.name, monthly_amount, alert_below_amount,"
        " month_starts_on, added_amount, carried_over_amount, spent_amount, reserved_amount"
        " FROM budgets b JOIN ai_providers p ON p.id = ai_provider_id JOIN budget_months m ON m.budget_id = b.id"
        " ORDER BY b.id",
    ) == [
        ("openai", 50, Decimal("10.50"), TODAY, 50, 0, 0, 0),
        ("anthropic", 20, None, TODAY, 20, 0, 0, 0),
        ("northwind", 0, None, TODAY, 0, 0, 0, 0),
    ]
    assert await query_rows(engine, "SELECT * FROM gateway_keys") == []


async def test_limits_that_are_left_out_start_at_60_60000_and_5(admin, engine):
    await _add(admin)
    assert await query_rows(
        engine, "SELECT max_requests_per_minute, max_tokens_per_minute, max_running_requests FROM apps"
    ) == [(60, 60000, 5)]


async def test_audit_records_the_app_and_each_developer(admin, engine):
    await _add(admin, developers=[SAM, LEA])
    records = await query_rows(engine, f"SELECT done_by, action, app_id, developer, email FROM {AUDIT}")
    assert sorted(records, key=str) == [
        ("Raj", "app_added", 1, None, None),
        ("Raj", "developer_added", 1, "Lea", "lea@example.com"),
        ("Raj", "developer_added", 1, "Sam", "sam@example.com"),
    ]


async def test_each_row_was_created_when_the_audit_says_it_was_added(admin, engine):
    await _add(admin)
    [(when,)] = await query_rows(engine, "SELECT DISTINCT created_at FROM audit_records")
    for table in ("apps", "developers", "app_developers", "budgets"):
        dates = await query_rows(engine, f"SELECT DISTINCT created_at, modified_at FROM {table}")
        assert dates == [(when, when)], table
    # A budget's month is as old as its first day.
    day_began = datetime(TODAY.year, TODAY.month, TODAY.day).astimezone()
    dates = await query_rows(engine, "SELECT DISTINCT created_at, modified_at FROM budget_months")
    assert dates == [(day_began, day_began)]


async def test_a_forced_error_saves_nothing(admin, engine, monkeypatch):
    add_budgets = apps.add_budgets

    async def save_then_fail(session, *args):
        await add_budgets(session, *args)
        await session.flush()  # everything is in the database when it fails
        raise RuntimeError("forced")

    monkeypatch.setattr(apps, "add_budgets", save_then_fail)
    with pytest.raises(RuntimeError, match="forced"):
        await _add(admin)
    await _assert_nothing_saved(engine)


async def test_a_viewer_cannot_add_an_app(admin, engine):
    async with viewer_of(admin, engine) as viewer:
        answer = await _add(viewer)
    assert (answer.status_code, answer.json()["error"]["type"]) == (403, "not_allowed")
    await _assert_nothing_saved(engine)


# --- Refused forms ---


def _budgets_with(**changes):
    """The three budgets, with OpenAI's changed."""
    return [BUDGETS[0] | changes, *BUDGETS[1:]]


AMOUNT_RULE = "must be dollars from 0 to 1,000,000, with at most 2 decimals, like 50.00"
EVERY_PROVIDER = "budgets: each provider needs a monthly amount, once: OpenAI, Anthropic, Northwind AI"


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"name": "  "}, "name needed"),
        ({"name": "!!!"}, "an app name needs at least one letter or number"),
        ({"name": "Pi\u200blot"}, "name: can't contain invisible characters"),
        ({"developers": []}, "developers: an app needs at least one"),
        ({"developers": [SAM | {"email": ""}]}, "email needed"),
        ({"developers": [SAM, LEA | {"email": "lea@example"}]}, "email: must look like name@company.com"),
        ({"developers": [SAM, LEA | {"email": " SAM@example.com"}]}, "developers: the same email is there twice"),
        ({"budgets": BUDGETS[:2]}, EVERY_PROVIDER),
        ({"budgets": [*BUDGETS, BUDGETS[0]]}, EVERY_PROVIDER),
        ({"budgets": _budgets_with(provider="acme")}, "provider: Input should be 'openai', 'anthropic' or 'northwind'"),
        *(
            ({"budgets": _budgets_with(monthly_amount=amount)}, f"monthly_amount: {AMOUNT_RULE}")
            for amount in [None, "", "-1", "1.005", "1000000.01", "9" * 400, "1e3", "NaN", 50]
        ),
        ({"budgets": _budgets_with(alert_amount="-1")}, f"alert_amount: {AMOUNT_RULE}"),
        ({"max_running": 0}, "max_running: Input should be greater than or equal to 1"),
        ({"tokens_per_minute": 2**31}, "tokens_per_minute: Input should be less than or equal to 2147483647"),
    ],
)
async def test_a_form_that_breaks_a_rule_is_refused(admin, engine, changes, message):
    answer = await _add(admin, **changes)
    assert (answer.status_code, answer.json()) == (400, {"error": {"type": "bad_request", "message": message}})
    await _assert_nothing_saved(engine)


async def test_the_largest_amount_and_limit_are_saved(admin):
    answer = await _add(admin, budgets=_budgets_with(monthly_amount="1000000"), tokens_per_minute=2**31 - 1)
    assert answer.status_code == 200


@pytest.mark.parametrize("field", ["name", "developers", "budgets"])
async def test_a_missing_field_is_named(admin, field):
    form = _form()
    del form[field]
    answer = await admin.post("/api/apps", json=form)
    assert (answer.status_code, answer.json()["error"]["message"]) == (400, f"{field} needed")


async def test_a_missing_monthly_amount_is_named(admin):
    budgets = [{"provider": "openai", "alert_amount": None}, *BUDGETS[1:]]
    answer = await _add(admin, budgets=budgets)
    assert (answer.status_code, answer.json()["error"]["message"]) == (400, "monthly_amount needed")


# --- Taken names ---


@pytest.mark.parametrize("name", ["Pilot", "PILOT!", "Invalid"])
async def test_a_taken_name_is_refused(admin, engine, name):
    await _add(admin)
    answer = await _add(admin, name)
    assert (answer.status_code, answer.json()) == (409, TAKEN)
    assert len(await query_rows(engine, "SELECT id FROM apps")) == 1


async def test_a_name_another_app_used_before_stays_taken(admin, engine):
    await _add(admin)
    async with engine.begin() as conn:
        await _change_name(conn, "Pilot", "Rocket")
    answer = await _add(admin, "pi-lot")
    assert (answer.status_code, answer.json()) == (409, TAKEN)
    assert await query_rows(engine, "SELECT name FROM apps") == [("Rocket",)]


async def test_of_two_admins_adding_one_name_at_once_one_gets_it(admin, engine):
    # Both wait for a provider's row, or for the other one's app name.
    answers = await _add_at_once(
        admin, _form(), _form("PILOT", developers=[LEA]), hold="SELECT 1 FROM ai_providers FOR UPDATE"
    )
    assert sorted(answer.status_code for answer in answers) == [200, 409]
    assert next(answer.json() for answer in answers if answer.status_code == 409) == TAKEN
    assert len(await _developers(engine)) == 1


async def test_a_name_someone_is_just_renaming_away_from_is_taken(admin, engine):
    await _add(admin)
    async with engine.connect() as other, engine.connect() as watcher:
        await _change_name(other, "Pilot", "Rocket")
        request = asyncio.create_task(_add(admin))
        await wait_for_blocked(watcher, [request])
        await other.commit()
        answer = await request
    assert (answer.status_code, answer.json()) == (409, TAKEN)


# --- Developers who are already known ---


async def test_a_known_email_links_the_same_developer(admin, engine):
    await _add(admin)
    await _add(admin, "Rocket", developers=[SAM | {"email": "SAM@Example.com"}])
    assert await query_rows(engine, "SELECT name, email FROM developers") == [("Sam", "sam@example.com")]
    assert await _developers(engine) == [("Pilot", "Sam", "sam@example.com"), ("Rocket", "Sam", "sam@example.com")]
    assert await query_rows(engine, "SELECT id FROM audit_records WHERE action = 'developer_name_changed'") == []


async def test_a_known_email_with_another_name_changes_the_name(admin, engine):
    await _add(admin)
    await _add(admin, "Rocket", developers=[SAM | {"name": "Samuel"}])
    assert await _developers(engine) == [
        ("Pilot", "Samuel", "sam@example.com"), ("Rocket", "Samuel", "sam@example.com"),
    ]
    assert await query_rows(
        engine,
        f"SELECT done_by, action, app_id, developer, email, old_value, new_value FROM {AUDIT}"
        " WHERE id > 2 ORDER BY id",
    ) == [
        ("Raj", "app_added", 2, None, None, None, None),
        ("Raj", "developer_name_changed", None, "Samuel", "sam@example.com", "Sam", "Samuel"),
        ("Raj", "developer_added", 2, "Samuel", "sam@example.com", None, None),
    ]


async def test_apps_added_at_once_with_the_same_new_developers_share_them(admin, engine):
    # In different orders: none may wait for another forever.
    answers = await _add_at_once(
        admin,
        _form(developers=[SAM, LEA]),
        _form("Rocket", developers=[LEA, SAM]),
        _form("Comet", developers=[SAM, LEA]),
        hold="INSERT INTO developers (name, email) VALUES ('Lea', 'lea@example.com')",
    )
    assert [answer.status_code for answer in answers] == [200, 200, 200]
    assert len(await query_rows(engine, "SELECT id FROM developers")) == 2
    assert len(await _developers(engine)) == 6


# --- Emails whose capitals Python and the database see differently ---


async def test_a_known_email_is_found_when_only_the_database_sees_it_as_the_same(admin, engine):
    await _add(admin, developers=[SAM | {"email": "i@example.com"}])
    answer = await _add(admin, "Rocket", developers=[SAM | {"email": "İ@example.com"}])
    assert answer.status_code == 200
    assert await _developers(engine) == [("Pilot", "Sam", "i@example.com"), ("Rocket", "Sam", "i@example.com")]


async def test_two_emails_the_database_sees_as_the_same_are_refused_in_one_form(admin, engine):
    answer = await _add(admin, developers=[SAM | {"email": "i@example.com"}, LEA | {"email": "İ@example.com"}])
    assert (answer.status_code, answer.json()["error"]["message"]) == (
        400, "developers: the same email is there twice",
    )
    await _assert_nothing_saved(engine)


async def test_two_emails_only_python_sees_as_the_same_are_two_developers(admin, engine):
    answer = await _add(admin, developers=[SAM | {"email": "straße@x.com"}, LEA | {"email": "strasse@x.com"}])
    assert answer.status_code == 200
    assert len(await _developers(engine)) == 2
