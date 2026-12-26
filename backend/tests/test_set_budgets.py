"""Task 52: an admin changes an app's monthly amounts and alert levels."""
import asyncio
from datetime import date
from decimal import Decimal

import pytest
from sqlalchemy import text

from app.core.clock import Clock
from app.services import app_budgets
from app.services.crash_recovery import recover_crashed_requests
from app.services.providers.base import ProviderChunk
from app.services.top_ups import bring_all_budgets_up_to_date
from tests.helpers import (
    AUDIT,
    FakeProvider,
    at_once,
    make_settings,
    query_rows,
    refusal_of,
    running_gateway,
    send,
    sign_up,
    viewer_of,
    wait_for_blocked,
)

TODAY = date(2026, 12, 3)
AMOUNT_RULE = "must be dollars from 0 to 1,000,000, with at most 2 decimals, like 50.00"


@pytest.fixture
async def admin(engine, app_key):
    """Raj's browser. He's the admin. There's one app, with a budget at Northwind only: $50, alert at $10."""
    free_reply = FakeProvider(ProviderChunk(text="ok", tokens_in=0, tokens_out=0))
    async with running_gateway(make_settings(test_today=TODAY), providers={"northwind": free_reply}) as running:
        await sign_up(running)
        yield running


def _budget(provider="northwind", monthly_amount="50.00", alert_amount="10.00"):
    return {"provider": provider, "monthly_amount": monthly_amount, "alert_amount": alert_amount}


async def _set(browser, *changed, app_id=1):
    return await browser.post(f"/api/apps/{app_id}/budgets", json={"budgets": changed})


async def _set_amount(admin, monthly_amount):
    """Change Northwind's monthly amount."""
    answer = await _set(admin, _budget(monthly_amount=monthly_amount))
    assert answer.status_code == 200, answer.text


async def _start_month(engine, starts_on, *, monthly_amount=50, added=50, spent=0):
    """Northwind's budget as it would be with only this month."""
    async with engine.begin() as conn:
        await conn.execute(text("UPDATE budgets SET monthly_amount = :m"), {"m": monthly_amount})
        await conn.execute(
            text("UPDATE budget_months SET month_starts_on = :d, added_amount = :a, spent_amount = :s"),
            {"d": starts_on, "a": added, "s": spent},
        )


async def _spend_all(engine):
    """Leave nothing in the newest month."""
    async with engine.begin() as conn:
        await conn.execute(
            text(
                "UPDATE budget_months SET spent_amount = carried_over_amount + added_amount"
                " WHERE id = (SELECT max(id) FROM budget_months)"
            )
        )


async def _top_up(admin, day):
    """The gateway's day becomes this one, and the budgets are brought up to date."""
    admin.app.state.clock = Clock(day)
    await bring_all_budgets_up_to_date(admin.app.state.session_factory, day)


async def _months(engine, provider="northwind"):
    """(starts on, added, left) of each month."""
    return await query_rows(
        engine,
        "SELECT month_starts_on, added_amount, carried_over_amount + added_amount - spent_amount FROM budget_months m"
        f" JOIN budgets b ON b.id = budget_id JOIN ai_providers p ON p.id = ai_provider_id"
        f" WHERE p.name = '{provider}' ORDER BY m.id",
    )


async def _records(engine):
    return await query_rows(
        engine, f"SELECT done_by, action, app_id, provider, old_value, new_value FROM {AUDIT} ORDER BY id"
    )


# --- Saving and the audit ---


async def test_providers_without_a_budget_get_their_own_starting_today(admin, engine):
    changed = [_budget("openai", "50.00", "10.50"), _budget("anthropic", "20.00", None)]
    answer = await _set(admin, *changed)
    assert (answer.status_code, answer.json()) == (200, {"budgets": changed})
    assert await _months(engine, "openai") == [(TODAY, 50, 50)]
    assert await _months(engine, "anthropic") == [(TODAY, 20, 20)]
    assert await _records(engine) == [
        ("Raj", "monthly_amount_changed", 1, "openai", None, "$50.00"),
        ("Raj", "alert_level_changed", 1, "openai", None, "$10.50"),
        ("Raj", "monthly_amount_changed", 1, "anthropic", None, "$20.00"),
    ]


async def test_each_value_that_changed_is_in_the_audit_and_no_other(admin, engine):
    await _set(admin, _budget("openai", "50"), _budget("anthropic", "20"))
    before = len(await _records(engine))
    await _set(
        admin, _budget("openai", "20", "10"), _budget("anthropic", "20.00", None), _budget("northwind", "50", "5")
    )
    assert (await _records(engine))[before:] == [
        ("Raj", "monthly_amount_changed", 1, "openai", "$50.00", "$20.00"),
        ("Raj", "alert_level_changed", 1, "anthropic", "$10.00", None),
        ("Raj", "alert_level_changed", 1, "northwind", "$10.00", "$5.00"),
    ]
    assert await _saved(engine) == [
        ("anthropic", 20, None), ("northwind", 50, 5), ("openai", 20, 10),
    ]


async def test_a_forced_error_saves_nothing(admin, engine, monkeypatch):
    def fail(*_args, **_kwargs):
        raise RuntimeError("forced")

    before = await query_rows(engine, "SELECT * FROM budgets")
    monkeypatch.setattr(app_budgets, "add_audit_record", fail)
    with pytest.raises(RuntimeError, match="forced"):
        await _set(admin, _budget(monthly_amount="20"), _budget("openai"))
    assert await query_rows(engine, "SELECT * FROM budgets") == before


# --- A higher amount counts right away ---


async def test_35_left_is_65_after_a_raise_from_50_to_80(admin, engine):
    await _start_month(engine, date(2026, 11, 15), spent=15)
    await _set_amount(admin, "80")
    assert await _months(engine) == [(date(2026, 11, 15), 80, 65)]
    await _top_up(admin, date(2026, 12, 15))
    assert await _months(engine) == [(date(2026, 11, 15), 80, 65), (date(2026, 12, 15), 80, 145)]


async def test_a_raise_on_the_day_the_month_began_counts_right_away(admin, engine):
    await _start_month(engine, TODAY, spent=15)
    await _set_amount(admin, "80")
    assert await _months(engine) == [(TODAY, 80, 65)]


async def test_raising_again_after_lowering_adds_nothing_more(admin, engine):
    await _start_month(engine, date(2026, 11, 15), spent=15)
    for amount in ("80", "50", "80"):
        await _set_amount(admin, amount)
        assert await _months(engine) == [(date(2026, 11, 15), 80, 65)]


async def test_a_raise_when_a_top_up_was_due_counts_in_the_new_month(admin, engine):
    await _start_month(engine, date(2026, 11, 1), spent=15)
    await _set_amount(admin, "80")
    assert await _months(engine) == [(date(2026, 11, 1), 50, 35), (date(2026, 12, 1), 80, 115)]


async def test_an_app_that_is_over_budget_can_go_on_right_after_a_raise(admin, engine, app_key):
    await _start_month(engine, date(2026, 11, 15), monthly_amount="0.00001", added="0.00001")
    assert (await send(admin, app_key)).json()["error"]["type"] == "over_budget"
    await _set_amount(admin, "5")
    assert (await send(admin, app_key)).status_code == 200


async def test_a_raise_while_a_request_is_running_keeps_its_money_reserved(admin, engine, app_key):
    asked, may_answer = asyncio.Event(), asyncio.Event()

    class WaitingProvider(FakeProvider):
        async def stream_chat(self, *args, **kwargs):
            asked.set()
            await may_answer.wait()
            async for chunk in super().stream_chat(*args, **kwargs):
                yield chunk

    money = "SELECT added_amount, spent_amount, reserved_amount FROM budget_months"
    chunk = ProviderChunk(text="ok", tokens_in=1_000_000, tokens_out=0)
    admin.app.state.providers["northwind"] = WaitingProvider(chunk)
    await _start_month(engine, date(2026, 11, 15), spent=15)
    running = asyncio.create_task(send(admin, app_key))
    async with asyncio.timeout(10):
        await asked.wait()
    [(_, _, reserved)] = await query_rows(engine, money)
    assert reserved > 0

    await _set_amount(admin, "80")
    assert await query_rows(engine, money) == [(80, 15, reserved)]
    may_answer.set()
    assert (await running).status_code == 200
    assert await query_rows(engine, money) == [(80, Decimal("15.10"), 0)]


@pytest.mark.parametrize("spent", [0, 150])
async def test_a_raise_leaves_a_stopped_budget_to_the_request_that_restarts_it(admin, engine, app_key, spent):
    await _start_month(engine, date(2026, 6, 1), spent=spent)
    left = 150 - spent  # after the top-ups of July and August
    for amount in ("80", "0", "90") if left else ("80", "90"):  # $0 with nothing left would be no budget
        await _set_amount(admin, amount)
    stopped = await _months(engine)
    assert stopped[-1] == (date(2026, 8, 1), 50, left)

    await _spend_all(engine)
    assert (await send(admin, app_key)).status_code == 200
    assert (await _months(engine))[3:] == [(TODAY, 90, 90)]


# --- A lower amount counts from the next top-up ---


async def test_35_left_stays_35_and_is_55_after_the_next_top_up(admin, engine):
    await _start_month(engine, date(2026, 11, 15), spent=15)
    await _set_amount(admin, "20")
    assert await _months(engine) == [(date(2026, 11, 15), 50, 35)]
    await _top_up(admin, date(2026, 12, 15))
    assert await _months(engine) == [(date(2026, 11, 15), 50, 35), (date(2026, 12, 15), 20, 55)]


async def test_a_top_up_that_was_already_due_gets_the_old_amount(admin, engine):
    await _start_month(engine, date(2026, 11, 1), spent=15)
    await _set_amount(admin, "20")
    await _top_up(admin, date(2027, 1, 1))
    assert await _months(engine) == [
        (date(2026, 11, 1), 50, 35), (date(2026, 12, 1), 50, 85), (date(2027, 1, 1), 20, 105),
    ]


async def test_a_waiting_requests_money_stays_reserved(admin, engine):
    await _start_month(engine, date(2026, 11, 15), spent=15)
    async with engine.begin() as conn:
        await conn.execute(text("UPDATE budget_months SET carried_over_amount = 7, reserved_amount = 3"))
    await _set_amount(admin, "20")
    money = "SELECT added_amount, carried_over_amount, spent_amount, reserved_amount FROM budget_months"
    assert await query_rows(engine, money) == [(50, 7, 15, 3)]


async def test_a_stopped_budget_stays_stopped_until_its_money_runs_out(admin, engine, app_key):
    await _start_month(engine, date(2026, 6, 1))
    stopped = [(date(2026, 6, 1), 50, 50), (date(2026, 7, 1), 50, 100), (date(2026, 8, 1), 50, 150)]
    for amount in ("30", "0", "20"):  # also when it was $0 in between
        await _set_amount(admin, amount)
    await _top_up(admin, date(2027, 1, 1))
    assert await _months(engine) == stopped

    await _spend_all(engine)
    assert (await send(admin, app_key)).status_code == 200
    assert (await _months(engine))[-1] == (date(2027, 1, 1), 20, 20)


# --- From $0 to an amount ---


async def test_0_with_nothing_left_starts_today_like_a_new_budget(admin, engine, app_key):
    await _start_month(engine, date(2026, 6, 20), monthly_amount=0, added=0)
    assert (await send(admin, app_key)).json()["error"]["type"] == "no_budget"
    await _set_amount(admin, "50")
    assert (await send(admin, app_key)).status_code == 200
    await _top_up(admin, date(2027, 1, 2))
    assert await _months(engine) == [(date(2026, 6, 20), 0, 0), (TODAY, 50, 50)]
    await _top_up(admin, date(2027, 1, 3))
    assert (await _months(engine))[2:] == [(date(2027, 1, 3), 50, 100)]


@pytest.mark.parametrize(
    ("already_added", "new_amount", "added", "left"),
    [
        (0, "50", 50, 50),
        (50, "80", 80, 30),
        (50, "20", 50, 0),  # money that was already added isn't taken back, so it's never below $0
    ],
)
async def test_0_with_nothing_left_in_a_month_that_started_today(
    admin, engine, already_added, new_amount, added, left
):
    await _start_month(engine, TODAY, monthly_amount=0, added=already_added, spent=already_added)
    await _set_amount(admin, new_amount)
    assert await _months(engine) == [(TODAY, added, left)]


@pytest.mark.parametrize(
    ("starts_on", "left"),
    [
        (date(2026, 11, 15), "5.00"),  # its $0.10 was added this month, so it gets $4.90
        (date(2026, 10, 15), "5.10"),  # its $0.10 is from last month
    ],
)
async def test_0_with_10_cents_left_gets_the_new_amount_right_away(admin, engine, starts_on, left):
    await _start_month(engine, starts_on, monthly_amount=0, added="0.10")
    await _set_amount(admin, "5")
    assert (await _months(engine))[-1] == (date(2026, 11, 15), 5, Decimal(left))


async def test_0_with_money_left_gets_the_new_amount_once_for_this_month_and_none_for_those_before(admin, engine, app_key):
    await _start_month(engine, date(2026, 6, 15), monthly_amount=0, spent=15)
    # Used now and then, so it isn't a budget that stops after 3 unused months.
    for day in (date(2026, 6, 20), date(2026, 11, 20)):
        admin.app.state.clock = Clock(day)
        assert (await send(admin, app_key)).status_code == 200
    admin.app.state.clock = Clock(TODAY)

    await _set_amount(admin, "20")
    await _top_up(admin, date(2026, 12, 15))
    assert await _months(engine) == [
        (date(2026, 6, 15), 50, 35),
        *((date(2026, month, 15), 0, 35) for month in range(7, 11)),
        (date(2026, 11, 15), 20, 55),
        (date(2026, 12, 15), 20, 75),
    ]


async def test_0_with_money_left_and_unused_for_3_months_gets_no_top_up(admin, engine, app_key):
    await _start_month(engine, date(2026, 6, 15), monthly_amount=0, spent=15)
    await _set_amount(admin, "20")
    await _top_up(admin, date(2026, 12, 15))
    assert (await _months(engine))[-1] == (date(2026, 11, 15), 20, 55)

    await _spend_all(engine)
    assert (await send(admin, app_key)).status_code == 200
    assert (await _months(engine))[-1] == (date(2026, 12, 15), 20, 20)


# --- At the same moment ---


async def test_of_two_admins_at_once_the_second_starts_from_what_the_first_saved(admin, engine):
    await _set(admin, _budget("openai"))
    before = len(await _records(engine))
    # In opposite order: neither may wait for the other forever.
    answers = await at_once(
        engine,
        "SELECT 1 FROM apps FOR UPDATE",
        _set(admin, _budget("openai", "20"), _budget("northwind", "20")),
        _set(admin, _budget("northwind", "30"), _budget("openai", "30")),
    )
    assert [answer.status_code for answer in answers] == [200, 200]
    for provider in ("openai", "northwind"):
        first, second = [row[4:] for row in (await _records(engine))[before:] if row[3] == provider]
        assert first[0] == "$50.00"
        assert first[1] == second[0]
        assert {first[1], second[1]} == {"$20.00", "$30.00"}


@pytest.mark.parametrize(("new_amount", "added"), [("20", 50), ("80", 80)])
async def test_a_change_a_request_and_a_top_up_at_once_add_the_due_month_once(
    admin, engine, app_key, new_amount, added
):
    await _start_month(engine, date(2026, 11, 1), spent=15)
    changed, sent, _ = await at_once(
        engine,
        "SELECT 1 FROM budgets FOR UPDATE",
        _set(admin, _budget(monthly_amount=new_amount)),
        send(admin, app_key),
        bring_all_budgets_up_to_date(admin.app.state.session_factory, TODAY),
    )
    assert (changed.status_code, sent.status_code) == (200, 200)
    assert await _months(engine) == [(date(2026, 11, 1), 50, 35), (date(2026, 12, 1), added, 35 + added)]


async def test_of_two_raises_at_once_only_the_highest_amount_is_added(admin, engine):
    await _start_month(engine, date(2026, 11, 15), spent=15)
    await at_once(
        engine,
        "SELECT 1 FROM apps FOR UPDATE",
        _set(admin, _budget(monthly_amount="80")),
        _set(admin, _budget(monthly_amount="70")),
    )
    assert await _months(engine) == [(date(2026, 11, 15), 80, 65)]
    first, second = [row[4:] for row in await _records(engine)]
    assert first[0] == "$50.00"
    assert first[1] == second[0]
    assert {first[1], second[1]} == {"$80.00", "$70.00"}


async def test_a_change_and_crash_recovery_at_once_do_not_wait_for_each_other_forever(admin, engine):
    # Northwind gets months 1 and 3, OpenAI month 2. Crashed requests hold money in months 2 and 3.
    await _start_month(engine, date(2026, 11, 1))
    await _set(admin, _budget("openai"))
    await _top_up(admin, TODAY)
    assert await query_rows(engine, "SELECT id, budget_id FROM budget_months ORDER BY id") == [(1, 1), (2, 2), (3, 1)]
    async with engine.begin() as conn:
        await conn.execute(text("UPDATE budget_months SET reserved_amount = 1 WHERE id IN (2, 3)"))
        await conn.execute(
            text(
                "WITH crashed AS (INSERT INTO requests (request_code, gateway_key_id, status, prompt)"
                " SELECT id::text, 1, 'started', '{}' FROM budget_months WHERE id IN (2, 3) RETURNING id, request_code)"
                " INSERT INTO request_attempts (request_id, ai_provider_id, reserved_amount, budget_month_id)"
                " SELECT id, 1, 1, request_code::int FROM crashed"
            )
        )

    async with engine.connect() as gate, engine.connect() as watcher:
        await gate.execute(text("SELECT 1 FROM budget_months WHERE id = 2 FOR UPDATE"))
        # Recovery is first in line for month 2. It needs month 3 next, so the change may not hold that already.
        recovery = asyncio.create_task(
            recover_crashed_requests(admin.app.state.session_factory, recovered_at=admin.app.state.clock.now())
        )
        await wait_for_blocked(watcher, [recovery])
        change = asyncio.create_task(
            _set(admin, _budget(monthly_amount="20"), _budget("openai", monthly_amount="20"))
        )
        await wait_for_blocked(watcher, [recovery, change])
        await gate.rollback()
        recovered, answer = await asyncio.gather(recovery, change)

    assert (recovered, answer.status_code) == (2, 200)
    assert await query_rows(engine, "SELECT DISTINCT reserved_amount FROM budget_months") == [(0,)]
    assert await query_rows(engine, "SELECT DISTINCT monthly_amount FROM budgets") == [(20,)]


async def test_a_provider_that_is_being_switched_holds_up_no_change_and_no_request(admin, engine, app_key):
    async with engine.connect() as switch, asyncio.timeout(10):
        await switch.execute(text("UPDATE ai_providers SET is_down = is_down"))
        assert (await _set(admin, _budget(monthly_amount="80"))).status_code == 200
        assert (await send(admin, app_key)).status_code == 200


# --- Refused ---


async def test_a_viewer_cannot_change_budgets(admin, engine):
    async with viewer_of(admin, engine) as viewer:
        answer = await _set(viewer, _budget(monthly_amount="20"))
    assert refusal_of(answer) == (403, "not_allowed", "Only admins can do this")
    assert await query_rows(engine, "SELECT monthly_amount FROM budgets") == [(50,)]


async def test_an_unknown_app_is_refused(admin):
    assert refusal_of(await _set(admin, _budget(), app_id=99)) == (404, "not_found", "There is no such app")


@pytest.mark.parametrize(
    ("changed", "message"),
    [
        ([], "budgets: at least one provider is needed"),
        ([_budget(), _budget(monthly_amount="20")], "budgets: the same provider is there twice"),
        ([_budget("acme")], "provider: Input should be 'openai', 'anthropic' or 'northwind'"),
        ([_budget(monthly_amount="20"), _budget("openai", "-1")], f"monthly_amount: {AMOUNT_RULE}"),
        ([_budget(alert_amount="1.005")], f"alert_amount: {AMOUNT_RULE}"),
    ],
)
async def test_a_form_that_breaks_a_rule_is_refused(admin, engine, changed, message):
    assert refusal_of(await _set(admin, *changed)) == (400, "bad_request", message)
    assert await _saved(engine) == [("northwind", 50, 10)]


# --- Only what was changed is sent ---


async def _saved(engine):
    return await query_rows(
        engine,
        "SELECT p.name, monthly_amount, alert_below_amount FROM budgets"
        " JOIN ai_providers p ON p.id = ai_provider_id ORDER BY p.name",
    )


async def test_a_field_that_is_left_out_keeps_its_saved_value(admin, engine):
    """So an admin whose page is old can't take back what another one changed meanwhile."""
    await _set(admin, {"provider": "northwind", "alert_amount": "20"})
    records = len(await _records(engine))

    answer = await _set(admin, {"provider": "northwind", "monthly_amount": "60"})

    assert answer.json() == {"budgets": [_budget(monthly_amount="60.00", alert_amount="20.00")]}
    assert await _saved(engine) == [("northwind", 60, 20)]
    assert [row[1] for row in (await _records(engine))[records:]] == ["monthly_amount_changed"]


async def test_an_alert_level_sent_as_null_takes_the_alert_away(admin, engine):
    answer = await _set(admin, {"provider": "northwind", "alert_amount": None})
    assert answer.json() == {"budgets": [_budget(alert_amount=None)]}
    assert await _saved(engine) == [("northwind", 50, None)]


async def test_a_new_budget_needs_no_alert_level(admin, engine):
    answer = await _set(admin, {"provider": "openai", "monthly_amount": "5"})
    assert answer.json() == {"budgets": [_budget("openai", "5.00", None)]}
    assert await _saved(engine) == [("northwind", 50, 10), ("openai", 5, None)]


async def test_a_provider_without_a_budget_needs_a_monthly_amount(admin, engine):
    records = await _records(engine)
    changed = {"provider": "northwind", "monthly_amount": "60"}

    answer = await _set(admin, changed, {"provider": "openai", "alert_amount": "5"})

    assert refusal_of(answer) == (400, "bad_request", "monthly_amount needed")
    assert await _saved(engine) == [("northwind", 50, 10)]
    assert await _records(engine) == records


async def test_a_monthly_amount_cannot_be_sent_as_null(admin, engine):
    answer = await _set(admin, {"provider": "northwind", "monthly_amount": None})
    assert refusal_of(answer) == (400, "bad_request", f"monthly_amount: {AMOUNT_RULE}")
    assert await _saved(engine) == [("northwind", 50, 10)]
