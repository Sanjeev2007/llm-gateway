"""Task 62: while a real company is marked down, its requests go to the other one."""
import asyncio
from dataclasses import replace
from decimal import Decimal
import json

import pytest
from sqlalchemy import text

from app.budgets import max_request_cost
from app.outages import set_company_down
from app.providers.base import ProviderChunk, ProviderError
from app.settings import ModelPrice
from tests import test_anthropic, test_openai
from tests.helpers import (
    FakeProvider,
    StandInCompany,
    add_budget,
    budget_money,
    make_settings,
    only_part,
    running_gateway,
    send,
)
from tests.test_budget_reserve import HoldingProvider

OPENAI_MODEL = "gpt-6-luna"
ANTHROPIC_MODEL = "claude-haiku-5-5"


@pytest.fixture
async def key(engine, app_key):
    """The seeded app, with a budget at both real companies."""
    await add_budget(engine, "openai")
    await add_budget(engine, "anthropic")
    return app_key


@pytest.fixture
def companies():
    """Stand-ins for all three companies, each answering with its own name."""
    return {
        name: FakeProvider(ProviderChunk(text=f"from {name}", tokens_in=11, tokens_out=3))
        for name in ("openai", "anthropic", "northwind")
    }


async def _mark(client, company: str, down: bool = True) -> None:
    """Use the switch as an admin does."""
    state = client.app.state
    await set_company_down(state.session_factory, company, down, "Raj", state.clock.now())


async def _spend_all(engine, company: str) -> None:
    async with engine.begin() as conn:
        await conn.execute(
            text("UPDATE budget_months SET added = 0 WHERE budget_id = (SELECT id FROM budgets WHERE company = :c)"),
            {"c": company},
        )


async def _saved_requests(engine) -> list[tuple]:
    async with engine.connect() as conn:
        rows = await conn.execute(text("SELECT status, reason, reserved_amount FROM requests ORDER BY sent_at"))
        return [tuple(row) for row in rows]


def _reply_text(response) -> str:
    return response.json()["choices"][0]["message"]["content"]


async def test_anthropic_answers_for_openai_until_it_is_up_again(engine, key, monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "sk-pretend-openai-key")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-pretend-key")
    stand_in = StandInCompany(monkeypatch, test_anthropic.reply())
    settings = make_settings()
    # Its own price, so that a cost worked out with OpenAI's price would show.
    dearer = replace(settings.models[ANTHROPIC_MODEL], real_price=ModelPrice(Decimal(1), Decimal(5)))
    settings.models[ANTHROPIC_MODEL] = dearer

    async with running_gateway(settings) as client:
        await _mark(client, "openai")
        while_down = await send(client, key, model=OPENAI_MODEL)
        part = await only_part(engine)
        money_while_down = await budget_money(engine, "openai"), await budget_money(engine, "anthropic")

        await _mark(client, "openai", down=False)
        stand_in.reply = test_openai.stream(test_openai.piece("Hi", "stop"), test_openai.USAGE)
        when_up = await send(client, key, model=OPENAI_MODEL)

    assert (while_down.status_code, while_down.json()["model"]) == (200, ANTHROPIC_MODEL)
    assert (part.company, part.model, part.input_price) == ("anthropic", ANTHROPIC_MODEL, 1)
    assert part.real_cost == Decimal("0.000026")  # 11 and 3 tokens at Anthropic's price
    assert money_while_down == ((0, 0), (part.real_cost, 0))

    assert (when_up.status_code, when_up.json()["model"]) == (200, OPENAI_MODEL)
    assert await budget_money(engine, "anthropic") == (part.real_cost, 0)
    assert [(sent.url.host, json.loads(sent.content)["model"]) for sent in stand_in.sent] == [
        ("api.anthropic.com", ANTHROPIC_MODEL),
        ("api.openai.com", OPENAI_MODEL),
    ]


async def test_openai_answers_for_anthropic_and_the_saved_prompt_keeps_the_asked_model(engine, key, companies):
    async with running_gateway(providers=companies) as client:
        await _mark(client, "anthropic")
        response = await send(client, key, model=ANTHROPIC_MODEL)

    assert (_reply_text(response), response.json()["model"]) == ("from openai", OPENAI_MODEL)
    async with engine.connect() as conn:
        prompt = await conn.scalar(text("SELECT prompt FROM requests"))
    assert json.loads(prompt)["model"] == ANTHROPIC_MODEL


async def test_both_down_is_refused_at_once_and_the_fake_company_still_answers(engine, key, companies):
    async with running_gateway(providers=companies) as client:
        await _mark(client, "openai")
        await _mark(client, "anthropic")
        refused = await send(client, key, model=OPENAI_MODEL)
        fake = await send(client, key, model="northwind-1")

    error = refused.json()["error"]
    assert (refused.status_code, error["type"], error["message"]) == (503, "companies_down", "both companies are down")
    assert (companies["openai"].called, companies["anthropic"].called) == (False, False)
    assert (await _saved_requests(engine))[0] == ("refused", "both companies are down", None)
    assert await budget_money(engine, "openai") == await budget_money(engine, "anthropic") == (0, 0)
    assert _reply_text(fake) == "from northwind"


async def test_not_enough_money_at_the_backup_sends_nothing(engine, key, companies):
    await _spend_all(engine, "anthropic")
    async with running_gateway(providers=companies) as client:
        await _mark(client, "openai")
        response = await send(client, key, model=OPENAI_MODEL)

    error = response.json()["error"]
    assert (response.status_code, error["message"]) == (402, "over budget for Anthropic")
    assert "hint" not in error  # the only other one is OpenAI, which is down
    assert (companies["openai"].called, companies["anthropic"].called) == (False, False)
    assert await _saved_requests(engine) == [("refused", "over budget for Anthropic", None)]
    assert await budget_money(engine, "openai") == (0, 0)


async def test_no_budget_at_the_backup_sends_nothing(engine, app_key, companies):
    await add_budget(engine, "openai")
    async with running_gateway(providers=companies) as client:
        await _mark(client, "openai")
        response = await send(client, app_key, model=OPENAI_MODEL)

    assert (response.status_code, response.json()["error"]["message"]) == (402, "no budget for Anthropic")
    assert (companies["openai"].called, companies["anthropic"].called) == (False, False)
    assert await budget_money(engine, "openai") == (0, 0)


async def test_over_budget_does_not_suggest_a_company_that_is_down(engine, key, companies):
    await _spend_all(engine, "northwind")
    async with running_gateway(providers=companies) as client:
        await _mark(client, "openai")
        response = await send(client, key, model="northwind-1")

    assert response.json()["error"]["hint"] == "You can choose another company: Anthropic."


async def test_a_backup_that_fails_is_not_tried_again(engine, key, companies):
    companies["anthropic"] = FakeProvider(error=ProviderError("500: broken"))
    async with running_gateway(providers=companies) as client:
        await _mark(client, "openai")
        response = await send(client, key, model=OPENAI_MODEL)

    assert (response.status_code, response.json()["error"]["message"]) == (502, "provider failed")
    assert companies["openai"].called is False
    assert (await only_part(engine)).company == "anthropic"
    assert await budget_money(engine, "anthropic") == (0, 0)


async def test_a_running_request_finishes_at_a_company_marked_down_meanwhile(engine, key, companies):
    companies["openai"] = HoldingProvider(expected_waiting=1)
    async with running_gateway(providers=companies) as client:
        running = asyncio.create_task(send(client, key, model=OPENAI_MODEL))
        await asyncio.wait_for(companies["openai"].all_waiting.wait(), timeout=5)
        await _mark(client, "openai")
        following = await send(client, key, model=OPENAI_MODEL)
        companies["openai"].release.set()
        finished = await running

    assert (_reply_text(finished), _reply_text(following)) == ("ok", "from anthropic")
    spent, reserved = await budget_money(engine, "openai")
    assert spent > 0
    assert reserved == 0


async def test_a_crash_gives_back_the_money_held_at_the_backup(engine, key, companies):
    companies["anthropic"] = HoldingProvider(expected_waiting=1)
    settings = make_settings()
    held = max_request_cost(settings.models[ANTHROPIC_MODEL], [{"role": "user", "content": "Hi"}], 500)
    async with running_gateway(settings, providers=companies) as client:
        await _mark(client, "openai")
        request = asyncio.create_task(send(client, key, model=OPENAI_MODEL))
        await asyncio.wait_for(companies["anthropic"].all_waiting.wait(), timeout=5)
        assert await budget_money(engine, "openai") == (0, 0)
        assert await budget_money(engine, "anthropic") == (0, held)
        request.cancel()  # stops where it is, as in a crash
        await asyncio.gather(request, return_exceptions=True)

    async with running_gateway(settings, providers=companies):
        pass
    assert await budget_money(engine, "anthropic") == (0, 0)
    assert (await _saved_requests(engine))[0][:2] == ("failed", "gateway crashed")
