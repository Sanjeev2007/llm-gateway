"""Tasks 68 to 70: what comes after a try that failed, and the money of every try (US-13, US-14)."""
import asyncio
from datetime import date, timedelta
from decimal import Decimal

import pytest
from sqlalchemy import text

from app.core.clock import Clock
from app.services.budgets import max_request_cost
from app.services.providers.base import Provider, ProviderChunk, ProviderError
from app.services.providers.northwind import NorthwindProvider
from tests.helpers import (
    ATTEMPTS,
    NORTHWIND_PRICE,
    FakeProvider,
    TakesTurns,
    add_budget,
    answers_with,
    budget_money,
    make_settings,
    mark_down,
    post_chat,
    query_rows,
    refusal_of,
    run_sql,
    running_gateway,
    send,
    slow_changes,
    spend_all,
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


def months_change_slowly(engine):
    """Every change of a budget month takes a while, so that steps at the same moment really overlap."""
    return slow_changes(engine, "UPDATE ON budget_months", 0.05)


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


@pytest.mark.parametrize("stream", [False, True])
async def test_only_a_reply_of_the_backup_says_so_in_a_header(engine, app_key, stream):
    """Task 174. A second try at the asked provider is no backup, and a provider that's marked down isn't even tried."""
    await add_budget(engine, "openai")
    await add_budget(engine, "anthropic")
    northwind = TakesTurns(answers_with(1, 1), fails(), answers_with(1, 1), fails("silent"))
    openai, anthropic = answers_with(1, 1), answers_with(1, 1)
    no_model = {"messages": HI, "stream": stream}  # the app's default is OpenAI's
    async with running_gateway(
        providers={"northwind": northwind, "openai": openai, "anthropic": anthropic}
    ) as client:
        asked = await send(client, app_key, stream=stream)
        retry = await send(client, app_key, stream=stream)
        backup = await send(client, app_key, stream=stream)
        default = await post_chat(client, app_key, json=no_model)
        await mark_down(client, "openai")
        marked_down = await post_chat(client, app_key, json=no_model)

    answers = [asked, retry, backup, default, marked_down]
    assert [answer.status_code for answer in answers] == [200] * 5
    said = [answer.headers.get("X-Answered-By-Backup") for answer in answers]
    assert said == [None, None, "true", None, "true"]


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
    await run_sql(engine, "UPDATE apps SET max_running_requests = 8")
    async with months_change_slowly(engine), running_gateway(providers={"northwind": fails()}) as client:
        answers = await asyncio.gather(*[send(client, app_key) for _ in range(8)])

    assert {refusal_of(answer)[2] for answer in answers} == {"no budget for OpenAI"}  # the backup's
    assert len(await tries_of(engine)) == 16
    await assert_nothing_is_held_and_spent_is_what_the_tries_cost(engine)


async def test_a_retry_is_not_checked_against_the_limits_again(engine, app_key, monkeypatch):
    checked = []

    async def count(session, app, *_):
        checked.append(app.id)

    monkeypatch.setattr("app.services.gateway.check_limits", count)
    async with running_gateway(providers={"northwind": TakesTurns(fails(), answers_with(1, 1))}) as client:
        await send(client, app_key)
    assert checked == [1]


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


# --- Task 69: the backup ---


@pytest.fixture
async def key(engine, app_key):
    """The seeded app, with a budget at both real providers too."""
    await add_budget(engine, "openai")
    await add_budget(engine, "anthropic")
    return app_key


@pytest.mark.parametrize("kind", ["too_fast", "out_of_money", "key_refused", "silent"])
async def test_the_backup_answers_at_once_and_its_own_budget_pays(engine, key, kind):
    providers = {"openai": TakesTurns(fails(kind)), "anthropic": answers_with(1000, 200)}
    async with running_gateway(providers=providers) as client:
        response = await send(client, key, model="gpt-6-luna")

    assert (response.status_code, response.json()["model"]) == (200, "claude-haiku-5-5")
    assert await tries_of(engine) == [("openai", kind, 0), ("anthropic", None, Decimal("0.00018"))]
    assert await budget_money(engine, "openai") == (0, 0)
    assert await budget_money(engine, "anthropic") == (Decimal("0.00018"), 0)


async def test_after_a_hiccup_the_backup_comes_after_the_retry(engine, key):
    providers = {"openai": TakesTurns(fails(), fails("too_fast")), "anthropic": answers_with(1000, 200)}
    async with running_gateway(providers=providers) as client:
        assert (await send(client, key, model="gpt-6-luna")).status_code == 200

    assert [(provider, kind) for provider, kind, _ in await tries_of(engine)] == [
        ("openai", "hiccup"), ("openai", "too_fast"), ("anthropic", None),
    ]
    await assert_nothing_is_held_and_spent_is_what_the_tries_cost(engine)


def leaves_no_money_for_a_retry(engine, how: str) -> Provider:
    """Northwind AI, which answers once. Its budget has room for exactly one try."""

    class LosesItsBudget(FakeProvider):
        async def stream_chat(self, model, messages, max_tokens=500):
            await spend_all(engine, "northwind")
            raise ProviderError("500")
            yield

    half_a_reply = fails("hiccup", ProviderChunk(text="four"))
    return TakesTurns({"half a reply": half_a_reply, "budget taken away": LosesItsBudget()}[how])


@pytest.fixture
async def room_for_one_try(engine, app_key):
    await run_sql(engine, "UPDATE budget_months SET added_amount = :one", one=reserve_of("northwind-1"))


NO_MONEY_FOR_A_RETRY = [("half a reply", NORTHWIND_PRICE.cost(1, 1)), ("budget taken away", 0)]


@pytest.mark.parametrize(("how", "cost"), NO_MONEY_FOR_A_RETRY)
async def test_a_retry_that_its_budget_cannot_pay_goes_to_the_backup(engine, room_for_one_try, key, how, cost):
    providers = {"northwind": leaves_no_money_for_a_retry(engine, how), "openai": answers_with(1000, 200)}
    async with running_gateway(providers=providers) as client:
        response = await send(client, key)

    assert (response.status_code, response.json()["model"]) == (200, "gpt-6-luna")
    assert await tries_of(engine) == [("northwind", "hiccup", cost), ("openai", None, Decimal("0.00018"))]
    assert await budget_money(engine, "northwind") == (cost, 0)
    assert await budget_money(engine, "openai") == (Decimal("0.00018"), 0)


@pytest.mark.parametrize(("how", "cost"), NO_MONEY_FOR_A_RETRY)
async def test_with_no_money_for_the_retry_or_the_backup_the_app_is_told_about_the_backup(
    engine, room_for_one_try, app_key, how, cost
):
    providers = {"northwind": leaves_no_money_for_a_retry(engine, how), "openai": FakeProvider()}
    async with running_gateway(providers=providers) as client:
        response = await send(client, app_key)

    assert refusal_of(response) == (402, "no_budget", "no budget for OpenAI")
    assert await only_request(engine) == ("failed", "no budget for OpenAI", None)
    assert await tries_of(engine) == [("northwind", "hiccup", cost)]
    assert await budget_money(engine, "northwind") == (cost, 0)
    assert providers["openai"].called is False


async def test_with_no_money_for_the_retry_a_backup_that_is_marked_down_is_not_called(engine, room_for_one_try, key):
    providers = {"northwind": leaves_no_money_for_a_retry(engine, "half a reply"), "openai": FakeProvider()}
    async with running_gateway(providers=providers) as client:
        await mark_down(client, "openai")
        response = await send(client, key)

    assert refusal_of(response) == (402, "over_budget", "over budget for Northwind AI")
    assert providers["openai"].called is False


async def test_a_backup_that_was_not_needed_is_not_found_down(engine, key):
    providers = {"openai": TakesTurns(fails(), answers_with(1, 1)), "anthropic": FakeProvider()}
    async with running_gateway(providers=providers) as client:
        await mark_down(client, "anthropic")
        assert (await send(client, key, model="gpt-6-luna")).status_code == 200

    assert await query_rows(engine, "SELECT action::text FROM audit_records") == [("provider_marked_down",)]


async def test_the_backups_money_is_held_in_its_own_budget_while_it_answers(engine, key):
    anthropic = HoldingProvider(expected_waiting=1)
    async with running_gateway(providers={"openai": fails("too_fast"), "anthropic": anthropic}) as client:
        request = asyncio.create_task(send(client, key, model="gpt-6-luna"))
        await asyncio.wait_for(anthropic.all_waiting.wait(), timeout=5)
        assert await budget_money(engine, "openai") == (0, 0)
        assert await budget_money(engine, "anthropic") == (0, reserve_of("claude-haiku-5-5"))
        request.cancel()  # stops where it is, as in a crash
        await asyncio.gather(request, return_exceptions=True)

    async with running_gateway():
        pass
    assert await budget_money(engine, "anthropic") == (0, 0)


@pytest.mark.parametrize(
    ("asked", "backup", "type_", "message", "hint"),
    [
        # OpenAI just failed, so it isn't suggested.
        ("gpt-6-luna", "anthropic", "over_budget", "over budget for Anthropic", None),
        (
            "northwind-1", "openai", "over_budget", "over budget for OpenAI",
            "You can choose another provider: Anthropic.",
        ),
    ],
)
async def test_not_enough_money_at_the_backup_sends_nothing_there(engine, key, asked, backup, type_, message, hint):
    await spend_all(engine, backup)
    providers = {name: fails("too_fast") for name in ("openai", "anthropic", "northwind")}
    async with running_gateway(providers=providers) as client:
        response = await send(client, key, model=asked)

    assert refusal_of(response) == (402, type_, message)
    assert response.json()["error"].get("hint") == hint
    assert providers[backup].called is False
    assert await only_request(engine) == ("failed", message, None)
    assert len(await tries_of(engine)) == 1
    await assert_nothing_is_held_and_spent_is_what_the_tries_cost(engine)


async def test_no_budget_at_the_backup_sends_nothing_there(engine, app_key):
    providers = {"northwind": fails("too_fast"), "openai": FakeProvider()}
    async with running_gateway(providers=providers) as client:
        response = await send(client, app_key)

    assert refusal_of(response) == (402, "no_budget", "no budget for OpenAI")
    assert providers["openai"].called is False
    assert await only_request(engine) == ("failed", "no budget for OpenAI", None)
    assert len(await tries_of(engine)) == 1
    await assert_nothing_is_held_and_spent_is_what_the_tries_cost(engine)


async def test_a_backup_that_is_marked_down_is_not_called(engine, key):
    providers = {"openai": fails(), "anthropic": FakeProvider()}
    async with running_gateway(providers=providers) as client:
        await mark_down(client, "anthropic")
        response = await send(client, key, model="gpt-6-luna")

    assert refusal_of(response) == (502, "provider_failed", "provider failed")
    assert providers["anthropic"].called is False
    assert [provider for provider, *_ in await tries_of(engine)] == ["openai", "openai"]


async def test_a_provider_marked_down_since_the_last_try_gets_no_retry(engine, key):
    class IsMarkedDown(FakeProvider):
        async def stream_chat(self, model, messages, max_tokens=500):
            await mark_down(client, "openai")
            raise ProviderError("500")
            yield

    providers = {"openai": TakesTurns(IsMarkedDown()), "anthropic": answers_with(1, 1)}
    async with running_gateway(providers=providers) as client:
        assert (await send(client, key, model="gpt-6-luna")).status_code == 200
    assert [provider for provider, *_ in await tries_of(engine)] == ["openai", "anthropic"]


async def test_the_backup_of_a_provider_that_is_down_gets_the_retry_and_there_is_no_third_provider(engine, key):
    providers = {"openai": FakeProvider(), "anthropic": TakesTurns(fails(), fails()), "northwind": FakeProvider()}
    async with running_gateway(providers=providers) as client:
        await mark_down(client, "openai")
        response = await send(client, key, model="gpt-6-luna")

    assert response.status_code == 502
    assert [provider for provider, *_ in await tries_of(engine)] == ["anthropic", "anthropic"]
    assert (providers["openai"].called, providers["northwind"].called) == (False, False)


async def test_after_the_backup_nothing_is_tried_not_even_the_asked_provider_that_is_up_again(engine, key):
    class AskedOneIsUpAgain(FakeProvider):
        async def stream_chat(self, model, messages, max_tokens=500):
            await mark_down(client, "openai", down=False)
            raise ProviderError("429", "too_fast")
            yield

    providers = {"openai": FakeProvider(), "anthropic": AskedOneIsUpAgain()}
    async with running_gateway(providers=providers) as client:
        await mark_down(client, "openai")
        response = await send(client, key, model="gpt-6-luna")

    assert refusal_of(response) == (502, "provider_failed", "provider failed")
    assert providers["openai"].called is False
    assert len(await tries_of(engine)) == 1


@pytest.mark.parametrize(("kind", "tries"), [("too_fast", 16), ("hiccup", 24)])
async def test_requests_going_opposite_ways_do_not_wait_for_each_other_forever(engine, key, kind, tries):
    await run_sql(engine, "UPDATE apps SET max_running_requests = 8")
    together = asyncio.Barrier(8)

    class FailsWhenAskedFirst(FakeProvider):
        """Fails the requests that name it, all at the same moment, and answers the ones it's the backup for."""

        async def stream_chat(self, model, messages, max_tokens=500):
            if messages[0]["content"] == model:
                await together.wait()
                raise ProviderError("it failed", kind)
            yield ProviderChunk(text="ok", tokens_in=1000, tokens_out=200)

    providers = {"openai": FailsWhenAskedFirst(), "anthropic": FailsWhenAskedFirst()}
    models = ["gpt-6-luna", "claude-haiku-5-5"] * 4
    async with months_change_slowly(engine), running_gateway(providers=providers) as client:
        answers = await asyncio.gather(*[send(client, key, model, model=model) for model in models])

    assert [answer.json()["model"] for answer in answers] == ["claude-haiku-5-5", "gpt-6-luna"] * 4
    assert len(await tries_of(engine)) == tries
    assert await budget_money(engine, "openai") == await budget_money(engine, "anthropic") == (Decimal("0.00072"), 0)


async def test_two_retries_without_money_going_opposite_ways_do_not_wait_for_each_other_forever(engine, key):
    await run_sql(engine, "UPDATE budget_months SET added_amount = :one", one=reserve_of("gpt-6-luna"))
    together = asyncio.Barrier(2)

    class WritesHalfAReply(FakeProvider):
        async def stream_chat(self, model, messages, max_tokens=500):
            yield ProviderChunk(text="four")
            await together.wait()
            raise ProviderError("500")

    providers = {"openai": WritesHalfAReply(), "anthropic": WritesHalfAReply()}
    async with months_change_slowly(engine), running_gateway(providers=providers) as client:
        answers = await asyncio.gather(*[send(client, key, model=m) for m in ("gpt-6-luna", "claude-haiku-5-5")])

    # Each budget had room for one try, and the other request's took that.
    assert [refusal_of(answer)[2] for answer in answers] == ["over budget for Anthropic", "over budget for OpenAI"]
    await assert_nothing_is_held_and_spent_is_what_the_tries_cost(engine)


# --- Task 70: both fail, and "written wrong" ---


async def test_both_fail_and_the_app_gets_the_request_id(engine, key):
    providers = {"openai": fails(), "anthropic": fails()}
    async with running_gateway(providers=providers) as client:
        response = await send(client, key, model="gpt-6-luna")

    [(code,)] = await query_rows(engine, "SELECT request_code FROM requests")
    error = {"type": "provider_failed", "message": "provider failed", "request_id": code}
    assert (response.status_code, response.json()) == (502, {"error": error})
    assert await only_request(engine) == ("failed", "provider failed", None)
    # The backup's own hiccup isn't tried again.
    assert [provider for provider, *_ in await tries_of(engine)] == ["openai", "openai", "anthropic"]
    await assert_nothing_is_held_and_spent_is_what_the_tries_cost(engine)


async def test_written_wrong_stops_and_tells_the_app(engine, key):
    providers = {"openai": FakeProvider(), "northwind": NorthwindProvider()}
    providers["northwind"].mode = "written_wrong"
    async with running_gateway(providers=providers) as client:
        response = await send(client, key)

    message = "bad request: 400 written wrong: the provider can't read this request"
    assert refusal_of(response) == (400, "bad_request", message)
    assert providers["openai"].called is False
    assert await only_request(engine) == ("failed", message, None)
    assert await tries_of(engine) == [("northwind", "written_wrong", 0)]
    await assert_nothing_is_held_and_spent_is_what_the_tries_cost(engine)


async def test_written_wrong_at_the_retry_stops_too(engine, key):
    providers = {"openai": TakesTurns(fails(), fails("written_wrong")), "anthropic": FakeProvider()}
    async with running_gateway(providers=providers) as client:
        response = await send(client, key, model="gpt-6-luna")

    assert refusal_of(response) == (400, "bad_request", "bad request: it was written_wrong")
    assert providers["anthropic"].called is False


async def test_written_wrong_at_the_backup_of_a_provider_that_is_down_is_not_the_apps_mistake(engine, key):
    providers = {"openai": FakeProvider(), "anthropic": fails("written_wrong")}
    async with running_gateway(providers=providers) as client:
        await mark_down(client, "openai")
        response = await send(client, key, model="gpt-6-luna")

    assert refusal_of(response) == (502, "provider_failed", "provider failed")
    assert await tries_of(engine) == [("anthropic", "written_wrong", 0)]


async def test_written_wrong_at_the_backup_is_a_failure_of_both(engine, key):
    providers = {"openai": fails("too_fast"), "anthropic": fails("written_wrong")}
    async with running_gateway(providers=providers) as client:
        response = await send(client, key, model="gpt-6-luna")

    assert refusal_of(response) == (502, "provider_failed", "provider failed")
    kinds = [kind for _, kind, _ in await tries_of(engine)]
    assert kinds == ["too_fast", "written_wrong"]
