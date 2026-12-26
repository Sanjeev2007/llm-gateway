"""Tasks 88 and 168: what's wrong now, for the notification center."""
from datetime import date, timedelta
from decimal import Decimal

import pytest

from app.core.errors import LIMIT_REASONS
from tests.helpers import (
    StoppedClock,
    add_unusable_key,
    another_browser,
    local,
    queries_of,
    query_rows,
    run_sql,
    running_gateway,
    send,
    sign_up,
    viewer_of,
)

NOW = local(2026, 12, 23, 12)
TODAY = NOW.date()


@pytest.fixture
async def admin(engine, app_key):
    """Raj's browser. He's the admin. There's one app, "Survey chat" (1), with $50 a month at Northwind."""
    async with running_gateway() as running:
        running.app.state.clock = StoppedClock(NOW)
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


# --- The two budget alerts ---

NEVER_USED_SINCE = date(2026, 9, 10)  # its top-up of 10 December didn't come
LOW = {
    "key": "low_budget:1:northwind",
    "kind": "low_budget",
    "app": {"id": 1, "name": "Survey chat"},
    "provider": "northwind",
    "left": "10.00",
    "alert_amount": "10.00",
}
STOPPED = {
    "key": "top_ups_stopped:1:northwind",
    "kind": "top_ups_stopped",
    "app": {"id": 1, "name": "Survey chat"},
    "provider": "northwind",
}


async def _set_budget(engine, *, monthly=50, alert=None, months=((TODAY, 0),)):
    """The app's one budget, with only these months: each (the day it starts, what was spent of its $50)."""
    await run_sql(
        engine, "UPDATE budgets SET monthly_amount = :m, alert_below_amount = :a WHERE id = 1", m=monthly, a=alert
    )
    await run_sql(engine, "DELETE FROM budget_months WHERE budget_id = 1")
    for starts_on, spent in months:
        await run_sql(
            engine,
            "INSERT INTO budget_months (budget_id, month_starts_on, added_amount, spent_amount) VALUES (1, :d, 50, :s)",
            d=starts_on,
            s=Decimal(spent),
        )


async def _kinds(browser):
    return [alert["kind"] for alert in (await _alerts(browser))["alerts"]]


async def _change_budget(admin, **change):
    answer = await admin.post("/api/apps/1/budgets", json={"budgets": [{"provider": "northwind", **change}]})
    assert answer.status_code == 200, answer.text


async def test_a_budget_is_in_the_list_from_its_alert_amount_down_until_its_raised(admin, viewer, engine):
    await _set_budget(engine, alert=10, months=[(TODAY, "39.99")])
    assert await _alerts(admin) == {"alerts": [], "more": 0}

    await run_sql(engine, "UPDATE budget_months SET spent_amount = 40")
    for browser in (admin, viewer):
        assert await _alerts(browser) == {"alerts": [LOW], "more": 0}

    await _change_budget(admin, monthly_amount="60")
    assert await _alerts(admin) == {"alerts": [], "more": 0}


async def test_a_lower_alert_amount_ends_the_alert_too(admin, engine):
    await _set_budget(engine, alert=10, months=[(TODAY, 40)])
    assert await _kinds(admin) == ["low_budget"]
    await _change_budget(admin, alert_amount="9.99")
    assert await _kinds(admin) == []


@pytest.mark.parametrize(
    ("monthly", "alert", "spent", "is_low"),
    [
        (50, None, 50, False),  # no alert amount: never low
        (50, 0, "49.99", False),
        (50, 0, 50, True),  # an alert at $0: when nothing is left
        (50, 0, "50.01", True),
        (50, 60, 0, True),  # an alert above the whole budget
        (0, 0, 50, False),  # $0 a month with nothing left is the same as no budget
        (0, 10, 50, False),
        (0, 10, 45, True),  # what's left of a budget that was set to $0 can still run out
        (0, None, 45, False),
    ],
)
async def test_which_budgets_are_low(admin, engine, monthly, alert, spent, is_low):
    await _set_budget(engine, monthly=monthly, alert=alert, months=[(TODAY, spent)])
    assert await _kinds(admin) == (["low_budget"] if is_low else [])


async def test_money_carried_over_and_money_still_reserved_count_as_left(admin, engine):
    await _set_budget(engine, alert=10, months=[(date(2026, 11, 23), 0), (TODAY, 45)])
    assert (await _alerts(admin))["alerts"][0]["left"] == "5.00"

    await run_sql(engine, "UPDATE budget_months SET reserved_amount = 5")  # one is held in the older month
    assert (await _alerts(admin))["alerts"][0]["left"] == "10.00"
    [budget] = (await admin.get("/api/apps/1")).json()["budgets"]
    assert budget["left"] == "10.00"

    await run_sql(engine, "UPDATE budget_months SET carried_over_amount = 0.01 WHERE month_starts_on = :d", d=TODAY)
    assert await _kinds(admin) == []


async def test_a_budget_whose_top_up_is_due_gets_it_first(admin, engine):
    await _set_budget(engine, alert=10, months=[(date(2026, 11, 23), 50)])
    assert await _kinds(admin) == []

    await _set_budget(engine, alert=60, months=[(date(2026, 11, 23), 50)])
    [alert] = (await _alerts(admin))["alerts"]
    assert (alert["kind"], alert["left"]) == ("low_budget", "50.00")


async def test_stopped_top_ups_are_in_the_list_until_they_start_again(admin, engine, app_key):
    await _set_budget(engine, months=[(NEVER_USED_SINCE, 50)])
    # Asked twice: the first time also adds the months from before it stopped.
    for _ in range(2):
        assert await _alerts(admin) == {"alerts": [STOPPED], "more": 0}

    # Too little is left for a request, so it starts the top-ups again.
    await run_sql(engine, "UPDATE budget_months SET carried_over_amount = 0, spent_amount = 50")
    assert (await send(admin, app_key)).status_code == 200
    assert await _alerts(admin) == {"alerts": [], "more": 0}


async def test_top_ups_that_go_on_or_were_never_wanted_havent_stopped(admin, engine):
    await _set_budget(engine, months=[(date(2026, 9, 24), 0)])  # its 3 months end tomorrow
    assert await _kinds(admin) == []
    await _set_budget(engine, monthly=0, months=[(NEVER_USED_SINCE, 0)])
    assert await _kinds(admin) == []


async def test_a_stopped_budget_with_little_left_is_only_stopped_also_after_its_raised(admin, engine):
    # 3 months of $50, with $140 spent: what's left is at the alert amount.
    await _set_budget(engine, alert=10, months=[(NEVER_USED_SINCE, 140)])
    assert await _alerts(admin) == {"alerts": [STOPPED], "more": 0}

    await _change_budget(admin, monthly_amount="60")  # adds nothing until a request starts it again
    [budget] = (await admin.get("/api/apps/1")).json()["budgets"]
    assert (budget["left"], budget["in_warning"]) == ("10.00", True)
    assert await _alerts(admin) == {"alerts": [STOPPED], "more": 0}


@pytest.mark.parametrize(("month", "kind"), [((TODAY, 45), "low_budget"), ((NEVER_USED_SINCE, 0), "top_ups_stopped")])
async def test_a_deleted_app_has_no_alerts(admin, engine, month, kind):
    await _set_budget(engine, alert=10, months=[month])
    assert await _kinds(admin) == [kind]
    await run_sql(engine, "UPDATE apps SET is_deleted = true")
    assert await _kinds(admin) == []
    assert (await admin.get("/api/apps/1")).json()["budgets"][0]["in_warning"] is False


async def _add_apps(engine, *names, starts_on=TODAY, spent=45):
    """Apps with one budget each, with $50 a month and an alert at $10."""
    await run_sql(
        engine,
        "WITH app AS (INSERT INTO apps (name) SELECT unnest(CAST(:names AS text[])) RETURNING id),"
        " budget AS (INSERT INTO budgets (app_id, ai_provider_id, monthly_amount, alert_below_amount)"
        " SELECT app.id, p.id, 50, 10 FROM app, ai_providers p WHERE p.name = 'openai' RETURNING id)"
        " INSERT INTO budget_months (budget_id, month_starts_on, added_amount, spent_amount)"
        " SELECT id, :d, 50, :s FROM budget",
        names=list(names),
        d=starts_on,
        s=spent,
    )


async def test_low_budgets_come_first_then_stopped_ones_each_by_name(admin, engine):
    await _add_apps(engine, "Beta", "alpha", "Gamma")
    await _add_apps(engine, "Aardvark", starts_on=NEVER_USED_SINCE, spent=0)
    alerts = (await _alerts(admin))["alerts"]
    assert [(alert["kind"], alert["app"]["name"]) for alert in alerts] == [
        ("low_budget", "alpha"), ("low_budget", "Beta"), ("low_budget", "Gamma"), ("top_ups_stopped", "Aardvark")
    ]


async def test_the_list_has_50_and_says_how_many_more_there_are(admin, engine):
    names = [f"App {number:02}" for number in range(62)]
    await _add_apps(engine, *names[:50])
    found = await _alerts(admin)
    assert (len(found["alerts"]), found["more"]) == (50, 0)

    await _add_apps(engine, *names[50:])
    found = await _alerts(admin)
    assert ([alert["app"]["name"] for alert in found["alerts"]], found["more"]) == (names[:50], 12)


async def test_more_apps_dont_take_more_queries(admin, engine):
    await _add_apps(engine, "Low 0")
    await _add_apps(engine, "Stopped 0", starts_on=NEVER_USED_SINCE)
    await _alerts(admin)  # adds the months from before it stopped
    few = await queries_of(admin, _alerts)

    await _add_apps(engine, *(f"Low {number}" for number in range(1, 20)))
    await _add_apps(engine, *(f"Stopped {number}" for number in range(1, 20)), starts_on=NEVER_USED_SINCE)
    await _alerts(admin)
    assert len(await queries_of(admin, _alerts)) == len(few)


async def test_an_apps_page_marks_its_budgets_in_warning(admin, viewer, engine):
    async def marks(browser):
        budgets = (await browser.get("/api/apps/1")).json()["budgets"]
        return {budget["provider"]: budget["in_warning"] for budget in budgets}

    await _add_apps(engine, "Another app")  # its OpenAI budget is low, which says nothing about this one's
    await _set_budget(engine, alert=10, months=[(TODAY, 40)])
    await _change_budget(admin, provider="openai", monthly_amount="50", alert_amount="10")
    for browser in (admin, viewer):
        assert await marks(browser) == {"openai": False, "northwind": True}

    await _set_budget(engine, months=[(NEVER_USED_SINCE, 0)])
    assert (await marks(admin))["northwind"] is True


# --- Task 168: providers, apps at their limit and people waiting ---


@pytest.mark.parametrize("provider", ["openai", "anthropic"])  # Northwind AI has no outage switch
async def test_a_provider_thats_marked_down_is_in_the_list_until_its_up(admin, viewer, provider):
    await admin.post(f"/api/providers/{provider}/down")
    down = {"key": f"provider_down:{provider}", "kind": "provider_down", "provider": provider}
    for browser in (admin, viewer):
        assert await _alerts(browser) == {"alerts": [down], "more": 0}

    await admin.post(f"/api/providers/{provider}/up")
    assert await _alerts(admin) == {"alerts": [], "more": 0}


async def _fail_at_northwind(admin, app_key):
    """5 requests whose try at Northwind fails. Its backup is OpenAI's model, where the app has no budget."""
    await admin.put("/api/providers/northwind/mode", json={"mode": "too_many_requests"})
    for _ in range(5):
        await send(admin, app_key)
    await admin.put("/api/providers/northwind/mode", json={"mode": "normal"})


FAILING = {"key": "provider_failing:northwind", "kind": "provider_failing", "provider": "northwind"}


async def test_a_provider_that_keeps_failing_is_in_the_list_until_it_answers_again(admin, viewer, app_key):
    await _fail_at_northwind(admin, app_key)
    for browser in (admin, viewer):
        assert await _alerts(browser) == {"alerts": [FAILING], "more": 0}

    assert (await send(admin, app_key)).status_code == 200
    assert await _alerts(admin) == {"alerts": [], "more": 0}


async def test_a_provider_thats_marked_down_doesnt_also_keep_failing(admin, engine, app_key):
    await _fail_at_northwind(admin, app_key)
    # As if the 5 failed tries were at OpenAI, which can be marked down.
    await run_sql(engine, "UPDATE request_attempts SET ai_provider_id = (SELECT id FROM ai_providers WHERE name = 'openai')")
    assert await _kinds(admin) == ["provider_failing"]

    await admin.post("/api/providers/openai/down")
    assert await _kinds(admin) == ["provider_down"]


def _at_limit(app_id, name, limit):
    app = {"id": app_id, "name": name}
    return {"key": f"app_limited:{app_id}", "kind": "app_limited", "app": app, "limit": limit}


async def _limit(engine, column, value):
    await run_sql(engine, f"UPDATE apps SET {column} = :v WHERE id = 1", v=value)


@pytest.mark.parametrize(
    ("column", "limit"),
    [
        ("max_requests_per_minute", "requests_per_minute"),
        ("max_tokens_per_minute", "tokens_per_minute"),
        ("max_running_requests", "max_running"),
    ],
)
async def test_an_app_thats_refused_for_a_limit_is_in_the_list_with_that_limit(admin, engine, app_key, column, limit):
    await _limit(engine, column, 1)
    assert (await send(admin, app_key)).status_code == 200
    # As if the request still ran, for the limit of requests at once.
    if limit == "max_running":
        await run_sql(engine, "UPDATE requests SET status = 'started'")
    assert await _kinds(admin) == []

    assert (await send(admin, app_key)).status_code == 429
    assert await _alerts(admin) == {"alerts": [_at_limit(1, "Survey chat", limit)], "more": 0}


async def test_it_stays_for_5_minutes_after_the_last_refusal_also_when_one_gets_through(admin, engine, app_key):
    clock = admin.app.state.clock
    await _limit(engine, "max_requests_per_minute", 1)
    await send(admin, app_key)
    assert (await send(admin, app_key)).status_code == 429

    clock.time = NOW + timedelta(minutes=2)
    assert (await send(admin, app_key)).status_code == 200
    clock.time = NOW + timedelta(minutes=5)
    assert await _kinds(admin) == ["app_limited"]
    clock.time += timedelta(seconds=1)
    assert await _kinds(admin) == []


async def test_after_the_clock_is_put_back_a_refusal_from_later_doesnt_count(admin, engine):
    await _add_refused(engine, "Flood")
    admin.app.state.clock.time = NOW - timedelta(seconds=1)
    assert await _kinds(admin) == []


async def test_it_names_the_newest_limit(admin, engine, app_key):
    await _limit(engine, "max_requests_per_minute", 1)
    await send(admin, app_key)
    await send(admin, app_key)

    admin.app.state.clock.time = NOW + timedelta(seconds=1)
    await _limit(engine, "max_requests_per_minute", 60)
    await _limit(engine, "max_tokens_per_minute", 1)
    assert (await send(admin, app_key)).status_code == 429
    assert await _alerts(admin) == {"alerts": [_at_limit(1, "Survey chat", "tokens_per_minute")], "more": 0}


async def _add_refused(engine, *app_names, reason=LIMIT_REASONS[0]):
    """An app for each name, with a key and one request of just now."""
    for name in app_names:
        app_id = await run_sql(engine, "INSERT INTO apps (name) VALUES (:n) RETURNING id", n=name)
        await run_sql(
            engine,
            "INSERT INTO requests (request_code, gateway_key_id, status, status_reason, prompt, created_at)"
            " VALUES (gen_random_uuid()::text, :k, 'refused', :r, 'Hi', :t)",
            k=await add_unusable_key(engine, app_id),
            r=reason,
            t=NOW,
        )


async def test_only_a_refusal_for_a_limit_of_an_app_that_isnt_deleted_counts(admin, engine):
    await _add_refused(engine, "Poor", reason="over budget for OpenAI")
    await _add_refused(engine, "Gone")
    await run_sql(engine, "UPDATE apps SET is_deleted = true WHERE name = 'Gone'")
    assert await _kinds(admin) == []


async def test_apps_at_their_limit_are_by_name_and_no_slower_when_there_are_more(admin, engine):
    await _add_refused(engine, "Beta", "alpha")
    assert [alert["app"]["name"] for alert in (await _alerts(admin))["alerts"]] == ["alpha", "Beta"]

    few = await queries_of(admin, _alerts)
    await _add_refused(engine, *(f"App {number}" for number in range(20)))
    assert len(await queries_of(admin, _alerts)) == len(few)


async def test_who_waits_for_approval_is_in_the_list_for_admins_only(admin, viewer):
    async with another_browser(admin) as sam, another_browser(admin) as kim:
        await sign_up(sam, "Sam", "sam@example.com")
        one = {"key": "waiting", "kind": "waiting", "waiting": 1}
        assert await _alerts(admin) == {"alerts": [one], "more": 0}
        assert await _alerts(viewer) == {"alerts": [], "more": 0}

        # The same key: the bell sees from the number that more wait.
        await sign_up(kim, "Kim", "kim@example.com")
        assert await _alerts(admin) == {"alerts": [one | {"waiting": 2}], "more": 0}

    await admin.post("/api/people/approve", json={"username": "Sam"})
    await admin.post("/api/people/reject", json={"username": "Kim"})
    assert await _alerts(admin) == {"alerts": [], "more": 0}


async def test_providers_come_first_then_apps_at_their_limit_budgets_and_people(admin, engine):
    await _add_apps(engine, "Stopped", starts_on=NEVER_USED_SINCE, spent=0)
    await _add_apps(engine, "Low")
    await _add_refused(engine, "Flood")
    await admin.post("/api/providers/anthropic/down")
    async with another_browser(admin) as sam:
        await sign_up(sam, "Sam", "sam@example.com")

    assert await _kinds(admin) == ["provider_down", "app_limited", "low_budget", "top_ups_stopped", "waiting"]


async def test_the_50_and_the_rest_are_of_all_kinds_together(admin, engine):
    await _add_refused(engine, *(f"Flood {number:02}" for number in range(30)))
    await _add_apps(engine, *(f"Low {number:02}" for number in range(30)))
    await admin.post("/api/providers/openai/down")
    async with another_browser(admin) as sam:
        await sign_up(sam, "Sam", "sam@example.com")

    found = await _alerts(admin)
    kinds = [alert["kind"] for alert in found["alerts"]]
    assert kinds == ["provider_down"] + ["app_limited"] * 30 + ["low_budget"] * 19
    assert found["more"] == 12  # 11 budgets and the person
