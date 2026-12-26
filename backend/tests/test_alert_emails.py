"""Task 90: the admins get one email when a budget gets into warning."""
import asyncio
from datetime import date, timedelta
from decimal import Decimal
import threading

import pytest

from app.services import alert_emails, emails
from tests.helpers import (
    StandInGmail,
    StoppedClock,
    local,
    query_rows,
    run_sql,
    running_gateway,
    send,
    set_person,
    sign_up,
)

NOW = local(2026, 12, 23, 12)
TODAY = NOW.date()
A_MONTH_AGO = date(2026, 11, 23)
NEVER_USED_SINCE = date(2026, 9, 10)  # its top-up of 10 December didn't come


@pytest.fixture
def gmail(monkeypatch):
    return StandInGmail(monkeypatch)


@pytest.fixture
async def gateway(engine, app_key, gmail):
    """Raj is the admin. There's one app, "Survey chat" (1), with $50 a month at Northwind and an alert at $10."""
    async with running_gateway() as running:
        running.app.state.clock = StoppedClock(NOW)
        await sign_up(running)
        await _set_budget(engine)
        yield running


async def _set_budget(engine, *, starts_on=TODAY, spent="0", monthly=50, alert=10):
    """The app's one budget, with only this month, no email sent for it yet."""
    await run_sql(
        engine, "UPDATE budgets SET monthly_amount = :m, alert_below_amount = :a WHERE id = 1", m=monthly, a=alert
    )
    await run_sql(engine, "DELETE FROM budget_months WHERE budget_id = 1")
    await run_sql(
        engine,
        "INSERT INTO budget_months (budget_id, month_starts_on, added_amount, spent_amount) VALUES (1, :d, 50, :s)",
        d=starts_on,
        s=Decimal(spent),
    )


async def _spend(engine, amount):
    """So much is spent of the newest month."""
    await run_sql(
        engine,
        "UPDATE budget_months SET spent_amount = :s WHERE id = (SELECT max(id) FROM budget_months)",
        s=Decimal(amount),
    )


async def _add_low_apps(engine, *names):
    await run_sql(
        engine,
        "WITH app AS (INSERT INTO apps (name) SELECT unnest(CAST(:names AS text[])) RETURNING id),"
        " budget AS (INSERT INTO budgets (app_id, ai_provider_id, monthly_amount, alert_below_amount)"
        " SELECT app.id, p.id, 50, 10 FROM app, ai_providers p WHERE p.name = 'openai' RETURNING id)"
        " INSERT INTO budget_months (budget_id, month_starts_on, added_amount, spent_amount)"
        " SELECT id, :d, 50, 45 FROM budget",
        names=list(names),
        d=TODAY,
    )


async def _check(gateway, times=1):
    for _ in range(times):
        await gateway.app.state.alert_emails.check()


async def _marks(engine):
    return [mark for (mark,) in await query_rows(engine, "SELECT is_alert_sent FROM budget_months ORDER BY id")]


def _subjects(gmail):
    return [message["Subject"] for _, message in gmail.sent]


LOW = "Survey chat, Northwind AI: budget is low"
STOPPED = "Survey chat, Northwind AI: top-ups stopped, unused for 3 months"


async def test_reaching_the_alert_amount_sends_each_admin_one_email(gateway, gmail, engine, app_key):
    await sign_up(gateway, "Ana", "ana@example.com")
    await set_person(engine, "Ana", "role", "admin")
    await set_person(engine, "Ana", "status", "approved")
    await gateway.app.state.emails.finish()
    gmail.sent.clear()

    await _spend(engine, "39.99")
    await _check(gateway)
    assert gmail.sent == []

    await _spend(engine, "40")
    await _check(gateway)
    assert sorted(to for to, _ in gmail.sent) == [["ana@example.com"], ["raj@example.com"]]
    assert _subjects(gmail) == [LOW, LOW]
    assert gmail.sent[0][1].get_content() == (
        f"{LOW}\n$10.00 left, alert amount $10.00\nhttp://localhost:5173/apps/1?tab=settings#budgets\n"
    )

    assert (await send(gateway, app_key)).status_code == 200
    await _check(gateway, times=2)
    assert len(gmail.sent) == 2


async def test_a_restart_sends_no_second_email(gateway, gmail, engine):
    await _spend(engine, 45)
    await _check(gateway)
    async with running_gateway() as restarted:
        restarted.app.state.clock = StoppedClock(NOW)
        await _check(restarted)
    assert _subjects(gmail) == [LOW]


async def test_a_second_drop_sends_a_second_email(gateway, gmail, engine):
    await _spend(engine, 45)
    await _check(gateway)
    await _spend(engine, 20)
    await _check(gateway)
    assert await _marks(engine) == [False]
    await _spend(engine, 45)
    await _check(gateway, times=2)
    assert _subjects(gmail) == [LOW, LOW]


async def test_a_top_up_and_a_drop_between_two_checks_send_a_second_email(gateway, gmail, engine):
    await _set_budget(engine, starts_on=A_MONTH_AGO, spent="45")
    clock = gateway.app.state.clock
    clock.time = NOW - timedelta(days=1)
    await _check(gateway)
    clock.time = NOW
    assert (await gateway.get("/api/alerts")).json()["alerts"] == []  # which adds the month
    assert await _marks(engine) == [True, False]
    await _spend(engine, 50)
    await _check(gateway)
    assert _subjects(gmail) == [LOW, LOW]


async def test_a_top_up_that_stays_at_or_below_the_alert_amount_sends_none(gateway, gmail, engine):
    await _set_budget(engine, starts_on=A_MONTH_AGO, spent="45", alert=55)  # $5 left, and $55 after the top-up
    clock = gateway.app.state.clock
    clock.time = NOW - timedelta(days=1)
    await _check(gateway)
    clock.time = NOW
    await _check(gateway, times=2)
    assert await _marks(engine) == [True, True]
    assert _subjects(gmail) == [LOW]


async def test_a_month_that_starts_low_without_an_email_before_it_sends_one(gateway, gmail, engine):
    await _set_budget(engine, starts_on=A_MONTH_AGO, spent="45", alert=55)
    await _check(gateway, times=2)
    assert await _marks(engine) == [False, True]
    assert _subjects(gmail) == [LOW]


async def test_stopped_top_ups_are_emailed_once_also_without_an_alert_amount(gateway, gmail, engine):
    await _set_budget(engine, starts_on=NEVER_USED_SINCE, alert=None)
    await _check(gateway, times=2)
    assert _subjects(gmail) == [STOPPED]
    assert "$150.00 left, no alert amount" in gmail.sent[0][1].get_content()


async def test_a_low_budget_whose_top_ups_then_stop_sends_no_second_email(gateway, gmail, engine):
    await _set_budget(engine, starts_on=NEVER_USED_SINCE, spent="145")  # $5 left after its 2 more top-ups
    clock = gateway.app.state.clock
    clock.time = local(2026, 12, 9, 12)
    await _check(gateway)
    assert _subjects(gmail) == [LOW]
    clock.time = NOW
    assert [alert["kind"] for alert in (await gateway.get("/api/alerts")).json()["alerts"]] == ["top_ups_stopped"]
    await _check(gateway)
    assert _subjects(gmail) == [LOW]


async def test_many_at_once_are_one_email_that_names_20(gateway, gmail, engine):
    await _set_budget(engine, starts_on=NEVER_USED_SINCE)
    await _add_low_apps(engine, *(f"App {number:02}" for number in range(31)))
    await _check(gateway, times=2)
    assert _subjects(gmail) == ["32 budgets need attention"]
    text = gmail.sent[0][1].get_content()
    assert text.count("budget is low") == 20
    assert "App 19, OpenAI" in text and "App 20" not in text
    assert text.endswith("and 12 more: http://localhost:5173\n")
    assert await query_rows(engine, "SELECT count(*) FROM budget_months WHERE is_alert_sent") == [(32,)]


async def test_an_old_app_name_with_a_line_break_can_be_sent(gateway, gmail, engine):
    await run_sql(engine, "UPDATE apps SET name = :name", name="Survey\nchat")
    await _spend(engine, 45)
    await _check(gateway)
    assert _subjects(gmail) == [LOW]


async def test_a_failed_email_is_tried_again_after_ten_minutes(gateway, gmail, engine, monkeypatch):
    time = 1000.0
    monkeypatch.setattr(alert_emails, "monotonic", lambda: time)
    gmail.error = OSError("no network")
    await _spend(engine, 45)
    await _check(gateway)
    assert (len(gmail.logins), await _marks(engine)) == (1, [False])

    gmail.error = None
    time += 599
    await _check(gateway)
    assert gmail.sent == []
    time += 1
    await _check(gateway, times=2)
    assert _subjects(gmail) == [LOW]


async def test_without_an_admin_nothing_is_marked_and_the_next_check_looks_again(gateway, gmail, engine):
    await set_person(engine, "Raj", "role", "viewer")
    await _spend(engine, 45)
    await _check(gateway)
    assert (gmail.sent, await _marks(engine)) == ([], [False])

    await set_person(engine, "Raj", "role", "admin")
    await _check(gateway)
    assert _subjects(gmail) == [LOW]


async def test_the_amounts_are_rounded_as_in_the_dashboard(gateway, gmail, engine):
    await _spend(engine, "50.5000437")
    await _check(gateway)
    assert "\n-$0.50 left, alert amount $10.00\n" in gmail.sent[0][1].get_content()


@pytest.mark.parametrize("failing_save", [1, 2, 3])
async def test_a_database_that_fails_around_a_send_loses_no_email(
    gateway, gmail, engine, monkeypatch, failing_save
):
    """Two budgets are marked, then Gmail fails and the marks come off. One of these saves fails too."""
    save_mark = alert_emails._save_mark
    saves = 0

    async def fail_once(*args):
        nonlocal saves
        saves += 1
        if saves == failing_save:
            raise OSError("database is gone")
        await save_mark(*args)

    monkeypatch.setattr(alert_emails, "_save_mark", fail_once)
    monkeypatch.setattr(alert_emails, "SECONDS_AFTER_A_FAILURE", 0)
    await _spend(engine, 45)
    await _add_low_apps(engine, "Other")
    gmail.error = OSError("no network")
    with pytest.raises(OSError, match="database is gone"):
        await _check(gateway)
    assert gmail.sent == []

    gmail.error = None
    await _check(gateway, times=2)
    assert (_subjects(gmail), await _marks(engine)) == (["2 budgets need attention"], [True, True])


@pytest.mark.parametrize(
    ("alert", "emails_sent"),
    [
        (55, 1),  # $55 after the top-up: still the same drop
        (10, 2),  # lifted, so the drop after it is a new one
    ],
)
async def test_a_top_up_while_the_email_is_sent(gateway, gmail, engine, alert, emails_sent):
    await _set_budget(engine, starts_on=A_MONTH_AGO, spent="45", alert=alert)
    state = gateway.app.state
    state.clock.time = NOW - timedelta(days=1)
    send_to_each = state.emails.send_to_each

    async def overtaken(*args):
        state.clock.time = NOW
        await gateway.get("/api/alerts")  # adds the month
        return await send_to_each(*args)

    state.emails.send_to_each = overtaken
    await _check(gateway)
    await _spend(engine, 50)
    await _check(gateway, times=2)
    assert (_subjects(gmail), await _marks(engine)) == ([LOW] * emails_sent, [True, True])


async def test_marking_one_budget_does_not_hold_up_another(gateway, gmail, engine, app_key):
    """While the mark of one budget waits for its lock, a request on the other is answered."""
    await _spend(engine, 45)
    await _add_low_apps(engine, "Other")
    async with engine.connect() as holder:
        await holder.exec_driver_sql("SELECT 1 FROM budgets WHERE id = 2 FOR UPDATE")
        checking = asyncio.create_task(_check(gateway))
        async with asyncio.timeout(5):
            while not await query_rows(
                engine,
                "SELECT 1 FROM pg_stat_activity WHERE datname = current_database() AND wait_event_type = 'Lock'",
            ):
                await asyncio.sleep(0.01)
            assert (await send(gateway, app_key)).status_code == 200
        assert not checking.done()
    await checking
    assert await _marks(engine) == [True, True]


# --- Once a minute ---


async def _until(is_so):
    async with asyncio.timeout(5):
        while not is_so():
            await asyncio.sleep(0.01)


async def test_it_checks_by_itself_and_survives_any_error(engine, app_key, gmail, monkeypatch, capsys):
    monkeypatch.setattr(alert_emails, "SECONDS_BETWEEN_CHECKS", 0.01)
    find_warnings = alert_emails.budgets_in_warning
    tries = 0

    async def down_at_first(*args):
        nonlocal tries
        tries += 1
        if tries <= 3:
            raise OSError("database is gone\n[parameters: secret]")
        return await find_warnings(*args)

    monkeypatch.setattr(alert_emails, "budgets_in_warning", down_at_first)
    async with running_gateway() as gateway:
        gateway.app.state.clock = StoppedClock(NOW)
        await sign_up(gateway)
        await _set_budget(engine, spent="45")
        await _until(lambda: gmail.sent)
        seen = tries
        await _until(lambda: tries > seen + 3)
    assert _subjects(gmail) == [LOW]
    err = capsys.readouterr().err
    assert err.count("can't check for alert emails: OSError: database is gone") == 1
    assert "secret" not in err


async def test_stopping_lets_a_running_check_finish_and_starts_no_other(engine, app_key, gmail, monkeypatch):
    monkeypatch.setattr(alert_emails, "SECONDS_BETWEEN_CHECKS", 0.01)
    async with running_gateway() as gateway:
        state = gateway.app.state
        state.clock = StoppedClock(NOW)
        await sign_up(gateway)
        send_to_each = state.emails.send_to_each
        is_sending = asyncio.Event()

        async def slowly(*args):
            is_sending.set()
            await asyncio.sleep(0.2)
            return await send_to_each(*args)

        state.emails.send_to_each = slowly
        await _set_budget(engine, spent="45")
        async with asyncio.timeout(5):
            await is_sending.wait()
    assert (_subjects(gmail), await _marks(engine)) == ([LOW], [True])
    assert state.alert_emails._task.done()


async def test_stopping_does_not_wait_for_ever_for_a_check(engine, gmail, monkeypatch):
    monkeypatch.setattr(alert_emails, "SECONDS_BETWEEN_CHECKS", 0.01)
    monkeypatch.setattr(emails, "SECONDS_TO_FINISH", 0.1)
    has_started = asyncio.Event()

    async def hang(*args):
        has_started.set()
        await asyncio.Event().wait()

    monkeypatch.setattr(alert_emails, "budgets_in_warning", hang)
    async with asyncio.timeout(5):
        async with running_gateway() as gateway:
            await has_started.wait()
    assert gateway.app.state.alert_emails._task.cancelled()


async def test_a_stop_during_a_slow_send_sends_no_second_email_after_the_restart(engine, app_key, gmail, monkeypatch):
    monkeypatch.setattr(alert_emails, "SECONDS_BETWEEN_CHECKS", 0.01)
    monkeypatch.setattr(emails, "SECONDS_TO_FINISH", 0.1)
    is_sending, release = threading.Event(), threading.Event()
    send_message = gmail.send_message

    def slowly(message, to_addrs):
        is_sending.set()
        release.wait(10)
        send_message(message, to_addrs)

    gmail.send_message = slowly
    async with running_gateway() as gateway:
        gateway.app.state.clock = StoppedClock(NOW)
        await sign_up(gateway)
        await _set_budget(engine, spent="45")
        await _until(is_sending.is_set)
    assert gateway.app.state.alert_emails._task.cancelled()
    release.set()
    await _until(lambda: gmail.sent)  # Gmail took it after all

    async with running_gateway() as restarted:
        restarted.app.state.clock = StoppedClock(NOW)
        await _check(restarted)
    assert (_subjects(gmail), await _marks(engine)) == ([LOW], [True])
