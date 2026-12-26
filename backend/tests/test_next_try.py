"""Tasks 68 to 70: what comes after a try that failed, and the money of every try (US-13, US-14)."""
import asyncio
from contextlib import asynccontextmanager
from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import text

from app.core.clock import Clock
from app.services.budgets import max_request_cost
from app.services.providers.base import ProviderError
from tests.helpers import (
    ATTEMPTS,
    FakeProvider,
    TakesTurns,
    answers_with,
    budget_money,
    make_settings,
    query_rows,
    refusal_of,
    running_gateway,
    send,
    wait_for_blocked,
)
from tests.test_budget_reserve import HoldingProvider

HI = [{"role": "user", "content": "Hi"}]


def fails(kind="hiccup", *chunks) -> FakeProvider:
    return FakeProvider(*chunks, error=ProviderError(f"it was {kind}", kind))


class FailsWhenReleased(HoldingProvider):
    async def stream_chat(self, model, messages, max_tokens=500):
        async for _ in super().stream_chat(model, messages, max_tokens):
            raise ProviderError("500 server error")
        yield


def reserve_of(model: str) -> Decimal:
    """What one try of a short "Hi" reserves at this model."""
    return max_request_cost(make_settings().models[model], HI, 500)


async def tries_of(engine) -> list[tuple]:
    """Each try: provider, how it failed, what it cost."""
    return await query_rows(engine, f"SELECT provider, failure_kind, real_cost FROM ({ATTEMPTS} ORDER BY a.id) tries")


async def only_request(engine) -> tuple:
    [request] = await query_rows(engine, "SELECT status::text, status_reason, reply FROM requests")
    return request


async def assert_nothing_is_held_and_spent_is_what_the_tries_cost(engine) -> None:
    query = (
        "SELECT m.reserved_amount, m.spent_amount, coalesce(sum(a.real_cost), 0) FROM budget_months m"
        " LEFT JOIN request_attempts a ON a.budget_month_id = m.id GROUP BY m.id"
    )
    for reserved, spent, cost_of_tries in await query_rows(engine, query):
        assert (reserved, spent) == (0, cost_of_tries)


@asynccontextmanager
async def months_change_slowly(engine):
    """Every change of a budget month takes a while, so that steps at the same moment really overlap."""
    async with engine.begin() as conn:
        await conn.execute(
            text(
                "CREATE FUNCTION slow_month() RETURNS trigger LANGUAGE plpgsql "
                "AS 'BEGIN PERFORM pg_sleep(0.05); RETURN NEW; END'"
            )
        )
        await conn.execute(
            text("CREATE TRIGGER slow_month BEFORE UPDATE ON budget_months FOR EACH ROW EXECUTE FUNCTION slow_month()")
        )
    try:
        yield
    finally:
        async with engine.begin() as conn:
            await conn.execute(text("DROP FUNCTION slow_month CASCADE"))


# --- Task 68: one retry after a small hiccup ---


async def test_a_hiccup_is_tried_once_more_and_the_second_answer_counts(engine, app_key):
    northwind = TakesTurns(fails(), answers_with(1000, 200))
    async with running_gateway(providers={"northwind": northwind}) as client:
        response = await send(client, app_key)

    assert (response.status_code, response.json()["choices"][0]["message"]["content"]) == (200, "ok")
    assert await only_request(engine) == ("done", None, "ok")
    assert await tries_of(engine) == [("northwind", "hiccup", 0), ("northwind", None, Decimal("0.00018"))]
    await assert_nothing_is_held_and_spent_is_what_the_tries_cost(engine)


async def test_a_retry_comes_half_a_second_after_the_failure(engine, app_key, monkeypatch):
    monkeypatch.setattr("app.services.next_try.RETRY_AFTER_SECONDS", 0.5)
    northwind = TakesTurns(fails(), answers_with(1, 1))
    async with running_gateway(providers={"northwind": northwind}) as client:
        await send(client, app_key)

    [(failed_at,), _] = await query_rows(engine, "SELECT ended_at FROM request_attempts ORDER BY id")
    [_, (retried_at,)] = await query_rows(engine, "SELECT created_at FROM request_attempts ORDER BY id")
    assert timedelta(seconds=0.5) <= retried_at - failed_at < timedelta(seconds=5)


async def test_nobody_can_take_a_retrys_money_in_between(engine, app_key):
    async with engine.begin() as conn:  # enough for one request
        await conn.execute(text("UPDATE budget_months SET added_amount = :one"), {"one": reserve_of("northwind-1")})
    northwind = TakesTurns(FailsWhenReleased(expected_waiting=1), answers_with(1, 1))
    first_call = northwind.turns[0]

    async with (
        running_gateway(providers={"northwind": northwind}) as client,
        engine.connect() as gate,
        engine.connect() as watcher,
    ):
        retried = asyncio.create_task(send(client, app_key))
        await asyncio.wait_for(first_call.all_waiting.wait(), timeout=5)
        # The retry waits for the budget, and right behind it another request.
        await gate.execute(text("SELECT 1 FROM budgets FOR UPDATE"))
        first_call.release.set()
        await wait_for_blocked(watcher, [retried])
        other = asyncio.create_task(send(client, app_key))
        await wait_for_blocked(watcher, [retried, other])
        await gate.rollback()

        assert ((await retried).status_code, (await other).status_code) == (200, 402)


async def test_many_hiccups_at_once_on_one_budget_do_not_wait_for_each_other_forever(engine, app_key):
    async with months_change_slowly(engine), running_gateway(providers={"northwind": fails()}) as client:
        answers = await asyncio.gather(*[send(client, app_key) for _ in range(8)])

    assert {answer.status_code for answer in answers} == {502}
    assert len(await tries_of(engine)) == 16
    await assert_nothing_is_held_and_spent_is_what_the_tries_cost(engine)


async def test_a_retry_is_not_checked_against_the_limits_again(engine, app_key, monkeypatch):
    checked = []

    async def count(session, app_id, now):
        checked.append(app_id)

    monkeypatch.setattr("app.services.gateway.check_limits", count)
    async with running_gateway(providers={"northwind": TakesTurns(fails(), answers_with(1, 1))}) as client:
        await send(client, app_key)
    assert checked == [1]


async def test_a_budget_taken_away_before_the_retry_ends_the_request(engine, app_key):
    class LosesItsBudget(FakeProvider):
        async def stream_chat(self, model, messages, max_tokens=500):
            async with engine.begin() as conn:
                await conn.execute(text("UPDATE budget_months SET added_amount = 0"))
            raise ProviderError("500")
            yield

    northwind = TakesTurns(LosesItsBudget())
    async with running_gateway(providers={"northwind": northwind}) as client:
        response = await send(client, app_key)

    assert refusal_of(response) == (402, "over_budget", "over budget for Northwind AI")
    assert await only_request(engine) == ("failed", "over budget for Northwind AI", None)
    assert await tries_of(engine) == [("northwind", "hiccup", 0)]
    await assert_nothing_is_held_and_spent_is_what_the_tries_cost(engine)


async def test_a_crash_during_the_retry_gives_back_only_what_the_retry_held(engine, app_key):
    northwind = TakesTurns(fails(), HoldingProvider(expected_waiting=1))
    async with running_gateway(providers={"northwind": northwind}) as client:
        request = asyncio.create_task(send(client, app_key))
        await asyncio.wait_for(northwind.turns[1].all_waiting.wait(), timeout=5)
        assert await budget_money(engine, "northwind") == (0, reserve_of("northwind-1"))
        request.cancel()  # stops where it is, as in a crash
        await asyncio.gather(request, return_exceptions=True)

    async with running_gateway():
        pass
    assert await budget_money(engine, "northwind") == (0, 0)
    assert await only_request(engine) == ("failed", "gateway crashed", None)
    errors = "SELECT error_message, failure_kind::text FROM request_attempts ORDER BY id"
    assert await query_rows(engine, errors) == [("it was hiccup", "hiccup"), ("gateway crashed", None)]


async def test_a_top_up_between_two_tries_leaves_each_in_its_own_month(engine, app_key):
    async with engine.begin() as conn:
        await conn.execute(text("UPDATE budget_months SET month_starts_on = '2026-12-15', added_amount = 50"))

    class CrossesTheTopUp(FakeProvider):
        async def stream_chat(self, model, messages, max_tokens=500):
            client.app.state.clock = Clock(today=date(2027, 1, 15))
            raise ProviderError("500")
            yield

    northwind = TakesTurns(CrossesTheTopUp(), answers_with(1000, 200))
    settings = make_settings(test_today=date(2027, 1, 14))
    async with running_gateway(settings, providers={"northwind": northwind}) as client:
        assert (await send(client, app_key)).status_code == 200

    months = (
        "SELECT month_starts_on, carried_over_amount, spent_amount, m.reserved_amount, a.is_failed FROM budget_months m"
        " JOIN request_attempts a ON a.budget_month_id = m.id ORDER BY m.id"
    )
    assert await query_rows(engine, months) == [
        (date(2026, 12, 15), 0, 0, 0, True),
        (date(2027, 1, 15), 50, Decimal("0.00018"), 0, False),
    ]
