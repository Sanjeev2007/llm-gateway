"""Tasks 62 and 63: while a real provider is marked down, its requests go to the other one, and the audit says so."""
import asyncio
from dataclasses import replace
from datetime import UTC, datetime
from decimal import Decimal
import json

import pytest
from sqlalchemy import text

from app.core.settings import ModelPrice
from app.services.budgets import max_request_cost
from app.services.outages import set_provider_down
from app.services.providers.base import ProviderChunk, ProviderError
from tests import test_anthropic, test_openai
from tests.helpers import (
    AUDIT,
    FakeProvider,
    StandInProvider,
    add_budget,
    answer_when_overtaken,
    audit_saves_slowly,
    budget_money,
    failures,
    make_settings,
    only_attempt,
    query_rows,
    running_gateway,
    send,
    wait_for_blocked,
)
from tests.test_budget_reserve import HoldingProvider

OPENAI_MODEL = "gpt-6-luna"
ANTHROPIC_MODEL = "claude-haiku-5-5"


@pytest.fixture
async def key(engine, app_key):
    """The seeded app, with a budget at both real providers."""
    await add_budget(engine, "openai")
    await add_budget(engine, "anthropic")
    return app_key


@pytest.fixture
def providers():
    """Stand-ins for all three providers, each answering with its own name."""
    return {
        name: FakeProvider(ProviderChunk(text=f"from {name}", tokens_in=11, tokens_out=3))
        for name in ("openai", "anthropic", "northwind")
    }


async def _mark(client, provider_name: str, down: bool = True) -> None:
    """Use the switch as an admin does. Nobody has signed up here, so there's no id to give."""
    state = client.app.state
    await set_provider_down(state.session_factory, provider_name, down, None, state.clock)


async def _spend_all(engine, provider_name: str) -> None:
    async with engine.begin() as conn:
        await conn.execute(
            text(
                "UPDATE budget_months SET added_amount = 0 WHERE budget_id ="
                " (SELECT b.id FROM budgets b JOIN ai_providers p ON p.id = ai_provider_id WHERE p.name = :c)"
            ),
            {"c": provider_name},
        )


async def _saved_requests(engine) -> list[tuple]:
    return await query_rows(engine, "SELECT status, status_reason FROM requests ORDER BY created_at")


def _reply_text(response) -> str:
    return response.json()["choices"][0]["message"]["content"]


async def test_anthropic_answers_for_openai_until_it_is_up_again(engine, key, monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "sk-pretend-openai-key")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-pretend-key")
    stand_in = StandInProvider(monkeypatch, test_anthropic.reply())
    settings = make_settings()
    # Its own price, so that a cost worked out with OpenAI's price would show.
    dearer = replace(settings.models[ANTHROPIC_MODEL], real_price=ModelPrice(Decimal(1), Decimal(5)))
    settings.models[ANTHROPIC_MODEL] = dearer

    async with running_gateway(settings) as client:
        await _mark(client, "openai")
        while_down = await send(client, key, model=OPENAI_MODEL)
        attempt = await only_attempt(engine)
        money_while_down = await budget_money(engine, "openai"), await budget_money(engine, "anthropic")

        await _mark(client, "openai", down=False)
        stand_in.reply = test_openai.stream(test_openai.piece("Hi", "stop"), test_openai.USAGE)
        when_up = await send(client, key, model=OPENAI_MODEL)

    assert (while_down.status_code, while_down.json()["model"]) == (200, ANTHROPIC_MODEL)
    assert (attempt.provider, attempt.model_name, attempt.input_price_per_million) == ("anthropic", ANTHROPIC_MODEL, 1)
    assert attempt.real_cost == Decimal("0.000026")  # 11 and 3 tokens at Anthropic's price
    assert money_while_down == ((0, 0), (attempt.real_cost, 0))

    assert (when_up.status_code, when_up.json()["model"]) == (200, OPENAI_MODEL)
    assert await budget_money(engine, "anthropic") == (attempt.real_cost, 0)
    assert [(sent.url.host, json.loads(sent.content)["model"]) for sent in stand_in.sent] == [
        ("api.anthropic.com", ANTHROPIC_MODEL),
        ("api.openai.com", OPENAI_MODEL),
    ]


async def test_openai_answers_for_anthropic_and_the_saved_prompt_keeps_the_asked_model(engine, key, providers):
    async with running_gateway(providers=providers) as client:
        await _mark(client, "anthropic")
        response = await send(client, key, model=ANTHROPIC_MODEL)

    assert (_reply_text(response), response.json()["model"]) == ("from openai", OPENAI_MODEL)
    async with engine.connect() as conn:
        prompt = await conn.scalar(text("SELECT prompt FROM requests"))
    assert json.loads(prompt)["model"] == ANTHROPIC_MODEL


async def test_both_down_is_refused_at_once_and_the_fake_provider_still_answers(engine, key, providers):
    async with running_gateway(providers=providers) as client:
        await _mark(client, "openai")
        await _mark(client, "anthropic")
        refused = await send(client, key, model=OPENAI_MODEL)
        fake = await send(client, key, model="northwind-1")

    error = refused.json()["error"]
    assert (refused.status_code, error["type"], error["message"]) == (503, "providers_down", "both providers are down")
    assert (providers["openai"].called, providers["anthropic"].called) == (False, False)
    assert (await _saved_requests(engine))[0] == ("refused", "both providers are down")
    assert await budget_money(engine, "openai") == await budget_money(engine, "anthropic") == (0, 0)
    assert _reply_text(fake) == "from northwind"


async def test_not_enough_money_at_the_backup_sends_nothing(engine, key, providers):
    await _spend_all(engine, "anthropic")
    async with running_gateway(providers=providers) as client:
        await _mark(client, "openai")
        response = await send(client, key, model=OPENAI_MODEL)

    error = response.json()["error"]
    assert (response.status_code, error["message"]) == (402, "over budget for Anthropic")
    assert "hint" not in error  # the only other one is OpenAI, which is down
    assert (providers["openai"].called, providers["anthropic"].called) == (False, False)
    assert await _saved_requests(engine) == [("refused", "over budget for Anthropic")]
    assert await query_rows(engine, "SELECT id FROM request_attempts") == []
    assert await budget_money(engine, "openai") == (0, 0)


async def test_no_budget_at_the_backup_sends_nothing(engine, app_key, providers):
    await add_budget(engine, "openai")
    async with running_gateway(providers=providers) as client:
        await _mark(client, "openai")
        response = await send(client, app_key, model=OPENAI_MODEL)

    assert (response.status_code, response.json()["error"]["message"]) == (402, "no budget for Anthropic")
    assert (providers["openai"].called, providers["anthropic"].called) == (False, False)
    assert await budget_money(engine, "openai") == (0, 0)


async def test_over_budget_does_not_suggest_a_provider_that_is_down(engine, key, providers):
    await _spend_all(engine, "northwind")
    async with running_gateway(providers=providers) as client:
        await _mark(client, "openai")
        response = await send(client, key, model="northwind-1")

    assert response.json()["error"]["hint"] == "You can choose another provider: Anthropic."


async def test_a_backup_that_fails_does_not_go_to_the_provider_that_is_down(engine, key, providers):
    providers["anthropic"] = FakeProvider(error=ProviderError("500: broken"))
    async with running_gateway(providers=providers) as client:
        await _mark(client, "openai")
        response = await send(client, key, model=OPENAI_MODEL)

    assert (response.status_code, response.json()["error"]["message"]) == (502, "provider failed")
    assert providers["openai"].called is False
    assert await failures(engine) == [("hiccup", "500: broken")] * 2  # it gets the retry
    assert await budget_money(engine, "anthropic") == (0, 0)


async def test_a_running_request_finishes_at_a_provider_marked_down_meanwhile(engine, key, providers):
    providers["openai"] = HoldingProvider(expected_waiting=1)
    async with running_gateway(providers=providers) as client:
        running = asyncio.create_task(send(client, key, model=OPENAI_MODEL))
        await asyncio.wait_for(providers["openai"].all_waiting.wait(), timeout=5)
        await _mark(client, "openai")
        following = await asyncio.wait_for(send(client, key, model=OPENAI_MODEL), timeout=5)
        providers["openai"].release.set()
        finished = await running

    assert (_reply_text(finished), _reply_text(following)) == ("ok", "from anthropic")
    spent, reserved = await budget_money(engine, "openai")
    assert spent > 0
    assert reserved == 0


async def test_a_crash_gives_back_the_money_held_at_the_backup(engine, key, providers):
    providers["anthropic"] = HoldingProvider(expected_waiting=1)
    settings = make_settings()
    held = max_request_cost(settings.models[ANTHROPIC_MODEL], [{"role": "user", "content": "Hi"}], 500)
    async with running_gateway(settings, providers=providers) as client:
        await _mark(client, "openai")
        request = asyncio.create_task(send(client, key, model=OPENAI_MODEL))
        await asyncio.wait_for(providers["anthropic"].all_waiting.wait(), timeout=5)
        assert await budget_money(engine, "openai") == (0, 0)
        assert await budget_money(engine, "anthropic") == (0, held)
        request.cancel()  # stops where it is, as in a crash
        await asyncio.gather(request, return_exceptions=True)

    async with running_gateway(settings, providers=providers):
        pass
    assert await budget_money(engine, "anthropic") == (0, 0)
    assert await _saved_requests(engine) == [("failed", "gateway crashed")]


async def _found_down(engine) -> list[str]:
    """The provider of each "found down" record."""
    query = f"SELECT provider FROM {AUDIT} WHERE action = 'provider_found_down' ORDER BY id"
    async with engine.connect() as conn:
        return list(await conn.scalars(text(query)))


async def _send_at_once(client, key, count: int) -> None:
    answers = await asyncio.gather(*[send(client, key, model=OPENAI_MODEL) for _ in range(count)])
    assert {answer.status_code for answer in answers} == {200}


async def test_each_outage_gets_two_records_without_a_who(engine, key, providers):
    async with running_gateway(providers=providers) as client:
        await send(client, key, model=OPENAI_MODEL)
        assert await _found_down(engine) == []  # it's up

        await _mark(client, "openai")
        for _ in range(5):
            await send(client, key, model=OPENAI_MODEL)
        assert await _found_down(engine) == ["openai"] * 2

        await _mark(client, "openai", down=False)
        await _mark(client, "openai")
        for _ in range(5):
            await send(client, key, model=OPENAI_MODEL)
        assert await _found_down(engine) == ["openai"] * 4

    query = "SELECT DISTINCT done_by_id, old_value, new_value FROM audit_records WHERE action = 'provider_found_down'"
    async with engine.connect() as conn:
        assert (await conn.execute(text(query))).all() == [(None, None, None)]


async def test_a_restart_during_an_outage_adds_no_records(engine, key, providers):
    async with running_gateway(providers=providers) as client:
        await _mark(client, "openai")
        for _ in range(2):
            await send(client, key, model=OPENAI_MODEL)

    async with running_gateway(providers=providers) as client:
        response = await send(client, key, model=OPENAI_MODEL)
    assert _reply_text(response) == "from anthropic"  # still down
    assert await _found_down(engine) == ["openai"] * 2


async def test_fifty_requests_at_once_give_exactly_two_records(engine, key, providers):
    async with running_gateway(providers=providers) as client, audit_saves_slowly(engine):
        await _mark(client, "openai")
        await _send_at_once(client, key, 50)
    assert await _found_down(engine) == ["openai"] * 2


async def test_a_refused_request_is_recorded_too_for_each_provider_it_found_down(engine, key, providers):
    async with running_gateway(providers=providers) as client:
        await _spend_all(engine, "anthropic")
        await _mark(client, "openai")
        over_budget = await send(client, key, model=OPENAI_MODEL)
        await _mark(client, "anthropic")
        both_down = await send(client, key, model=OPENAI_MODEL)

    assert (over_budget.status_code, both_down.status_code) == (402, 503)
    assert await _found_down(engine) == ["openai", "openai", "anthropic"]


async def test_a_provider_marked_up_at_the_same_moment_is_not_recorded_as_found_down(engine, key, providers):
    mark_up = "UPDATE ai_providers SET is_down = false WHERE name = 'openai'"
    async with running_gateway(providers=providers) as client:
        await _mark(client, "openai")
        await answer_when_overtaken(engine, mark_up, send(client, key, model=OPENAI_MODEL))
    assert await _found_down(engine) == []


async def test_a_found_down_record_that_had_to_wait_has_the_time_it_was_saved(engine, key, providers):
    async with (
        running_gateway(providers=providers) as client,
        engine.connect() as holder,
        engine.connect() as watcher,
    ):
        await _mark(client, "openai")
        await holder.execute(text("SELECT 1 FROM ai_providers WHERE name = 'openai' FOR UPDATE"))
        request = asyncio.create_task(send(client, key, model=OPENAI_MODEL))
        await wait_for_blocked(watcher, [request])
        its_turn = datetime.now(UTC)
        await holder.commit()
        await request
        found_at = await watcher.scalar(
            text("SELECT created_at FROM audit_records WHERE action = 'provider_found_down'")
        )
    assert found_at >= its_turn


async def test_once_an_outage_is_recorded_requests_do_not_wait_for_the_lock(engine, key, providers):
    async with running_gateway(providers=providers) as client, engine.connect() as holder:
        await _mark(client, "openai")
        await _send_at_once(client, key, 2)
        await holder.execute(text("SELECT 1 FROM ai_providers WHERE name = 'openai' FOR UPDATE"))
        await asyncio.wait_for(_send_at_once(client, key, 5), timeout=5)


async def test_a_switch_does_not_hold_up_requests_that_save_rows_for_the_provider(engine, key, providers):
    async with (
        running_gateway(providers=providers) as client,
        engine.connect() as holder,
        engine.connect() as watcher,
    ):
        # Stops the switch at its audit record, when it already has the provider locked.
        await holder.execute(text("LOCK TABLE audit_records IN SHARE MODE"))
        switching = asyncio.create_task(_mark(client, "openai"))
        await wait_for_blocked(watcher, [switching])
        response = await asyncio.wait_for(send(client, key, model=OPENAI_MODEL), timeout=5)
        await holder.commit()
        await switching
    assert _reply_text(response) == "from openai"
