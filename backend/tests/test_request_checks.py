"""Task 78: each check of a request is saved with it: key, limits, reserve and settle (US-16)."""
import asyncio
from datetime import timedelta

import pytest
from sqlalchemy.exc import IntegrityError

from app.services.limits import check_limits
from tests.helpers import (
    TakesTurns,
    add_budget,
    answers_with,
    budget_money,
    queries_of,
    query_rows,
    run_sql,
    running_gateway,
    send,
    spend_all,
)
from tests.test_next_try import fails, leaves_no_money_for_a_retry, reserve_of

# What a try reserves for and settles.
TRIED = [("reserve", True, "northwind"), ("settle", True, "northwind")]
ASKED = [("key", True, None), ("limits", True, None)]


async def checks_of(engine) -> list[tuple]:
    """Every saved check in the order noted: name, passed, the provider of its try."""
    query = (
        "SELECT c.name::text, c.is_passed, p.name FROM request_checks c"
        " LEFT JOIN request_attempts a ON a.id = c.request_attempt_id"
        " LEFT JOIN ai_providers p ON p.id = a.ai_provider_id ORDER BY c.id"
    )
    return await query_rows(engine, query)


async def leave_room_for_one_try(engine):
    await run_sql(engine, "UPDATE budget_months SET added_amount = :one", one=reserve_of("northwind-1"))


async def test_a_fine_request_has_all_four_passed_with_their_times(engine, app_key):
    async with running_gateway() as client:
        assert (await send(client, app_key)).status_code == 200

    assert await checks_of(engine) == ASKED + TRIED
    times = await query_rows(
        engine,
        "SELECT c.created_at, c.ended_at, r.created_at, c.request_id = r.id FROM request_checks c, requests r"
        " ORDER BY c.id",
    )
    for started, ended, arrived, of_the_request in times:
        assert of_the_request and arrived <= started <= ended < arrived + timedelta(seconds=10)
    assert times[0][0] == times[0][2]  # the key check began when the request arrived
    assert [started for started, *_ in times] == sorted(started for started, *_ in times)


async def test_a_check_takes_as_long_as_it_really_did(engine, app_key, monkeypatch):
    async def slow(session, app_id, now, timeouts):
        await asyncio.sleep(0.05)
        await check_limits(session, app_id, now, timeouts)

    monkeypatch.setattr("app.services.gateway.check_limits", slow)
    async with running_gateway() as client:
        await send(client, app_key)

    query = "SELECT ended_at - created_at FROM request_checks WHERE name = 'limits'"
    [(took,)] = await query_rows(engine, query)
    assert timedelta(seconds=0.05) <= took < timedelta(seconds=5)


async def test_a_clock_that_jumps_back_does_not_change_how_long_a_check_took(engine, app_key):
    async with running_gateway() as client:
        clock = client.app.state.clock
        real_now, asked = clock.now, []

        def an_hour_back_each_time():
            asked.append(True)
            return real_now() - timedelta(hours=len(asked) - 1)

        clock.now = an_hour_back_each_time
        assert (await send(client, app_key)).status_code == 200

    took = await query_rows(engine, "SELECT ended_at - created_at FROM request_checks")
    assert len(took) == 4
    assert all(timedelta(0) <= one < timedelta(seconds=10) for (one,) in took)


@pytest.mark.parametrize("key", ["gw_made_up", None])
async def test_a_made_up_or_missing_key_ends_at_the_key_check(engine, app_key, key):
    async with running_gateway() as client:
        assert (await send(client, key)).status_code == 401

    assert await checks_of(engine) == [("key", False, None)]


async def test_a_cancelled_key_ends_at_the_key_check(engine, app_key):
    await run_sql(engine, "UPDATE gateway_keys SET is_cancelled = true")
    async with running_gateway() as client:
        assert (await send(client, app_key)).status_code == 401

    assert await checks_of(engine) == [("key", False, None)]


async def test_an_app_at_its_limit_ends_at_the_limits(engine, app_key):
    await run_sql(engine, "UPDATE apps SET max_requests_per_minute = 1")
    async with running_gateway() as client:
        await send(client, app_key)
        assert (await send(client, app_key)).status_code == 429

    assert await checks_of(engine) == ASKED + TRIED + [("key", True, None), ("limits", False, None)]


async def test_a_request_without_budget_ends_at_the_reserve_and_keeps_its_checks(engine, app_key):
    await spend_all(engine, "northwind")
    async with running_gateway() as client:
        assert (await send(client, app_key)).status_code == 402

    # The step was undone, so there's no try. Its checks are saved with the refusal.
    assert await query_rows(engine, "SELECT id FROM request_attempts") == []
    assert await checks_of(engine) == ASKED + [("reserve", False, None)]
    assert await query_rows(engine, "SELECT DISTINCT request_id FROM request_checks") == [(2,)]


async def test_a_request_the_gateway_cannot_read_has_only_the_key_check(engine, app_key):
    async with running_gateway() as client:
        assert (await send(client, app_key, model="gpt-4o")).status_code == 400

    assert await checks_of(engine) == [("key", True, None)]


async def test_a_retry_has_a_reserve_and_a_settle_of_its_own(engine, app_key):
    northwind = TakesTurns(fails(), answers_with(1, 1))
    async with running_gateway(providers={"northwind": northwind}) as client:
        assert (await send(client, app_key)).status_code == 200

    assert await checks_of(engine) == ASKED + TRIED + TRIED
    query = "SELECT request_attempt_id FROM request_checks WHERE request_attempt_id IS NOT NULL ORDER BY id"
    assert await query_rows(engine, query) == [(1,), (1,), (2,), (2,)]


async def test_the_backup_has_a_second_reserve_and_settle(engine, app_key):
    await add_budget(engine, "openai")
    providers = {"northwind": fails("silent"), "openai": answers_with(1, 1)}
    async with running_gateway(providers=providers) as client:
        assert (await send(client, app_key)).status_code == 200

    assert await checks_of(engine) == ASKED + TRIED + [("reserve", True, "openai"), ("settle", True, "openai")]


async def test_a_backup_without_budget_ends_at_its_reserve(engine, app_key):
    async with running_gateway(providers={"northwind": fails("silent")}) as client:
        assert (await send(client, app_key)).status_code == 402

    assert await checks_of(engine) == ASKED + TRIED + [("reserve", False, None)]


async def test_a_retry_without_money_has_a_failed_reserve_and_the_backup_its_own(engine, app_key):
    await leave_room_for_one_try(engine)
    await add_budget(engine, "openai")
    providers = {"northwind": leaves_no_money_for_a_retry(engine, "half a reply"), "openai": answers_with(1, 1)}
    async with running_gateway(providers=providers) as client:
        assert (await send(client, app_key)).status_code == 200

    unpaid_retry = [("reserve", False, None)]
    backup = [("reserve", True, "openai"), ("settle", True, "openai")]
    assert await checks_of(engine) == ASKED + TRIED + unpaid_retry + backup


async def test_without_money_for_the_retry_or_the_backup_both_reserves_failed(engine, app_key):
    await leave_room_for_one_try(engine)
    providers = {"northwind": leaves_no_money_for_a_retry(engine, "half a reply")}
    async with running_gateway(providers=providers) as client:
        assert (await send(client, app_key)).status_code == 402

    assert await checks_of(engine) == ASKED + TRIED + [("reserve", False, None)] * 2


async def test_the_21st_made_up_key_is_not_saved_and_has_no_checks(engine, app_key):
    async with running_gateway() as client:
        answers = [await send(client, f"gw_made_up_{number}") for number in range(21)]

    assert [answer.status_code for answer in answers] == [401] * 20 + [429]
    assert await query_rows(engine, "SELECT count(*) FROM request_checks") == [(20,)]


async def test_the_checks_are_saved_together_with_the_request_or_not_at_all(engine, app_key):
    await run_sql(engine, "ALTER TABLE request_checks ADD CONSTRAINT full_up CHECK (false) NOT VALID")
    try:
        async with running_gateway() as client:
            with pytest.raises(IntegrityError):
                await send(client, app_key)

        assert await query_rows(engine, "SELECT id FROM requests") == []
        assert await budget_money(engine, "northwind") == (0, 0)
    finally:
        await run_sql(engine, "ALTER TABLE request_checks DROP CONSTRAINT full_up")


async def test_the_checks_of_one_step_are_saved_in_one_statement(engine, app_key):
    async with running_gateway() as client:
        statements = await queries_of(client, lambda browser: send(browser, app_key))

    saves = [statement for statement in statements if "request_checks" in statement]
    assert len(saves) == 2  # one as the request is let through, one as its reply is saved
