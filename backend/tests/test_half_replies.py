"""Task 73: a reply that breaks off is paid for by the budget of the provider that wrote it (US-06c, US-12)."""
import asyncio
from decimal import Decimal
import json

import pytest
import uvicorn

from app.core.settings import ReplyTimeouts
from app.main import create_app
from app.services.providers.base import ProviderChunk, ProviderError
from app.services.providers.northwind import NorthwindProvider
from tests.helpers import (
    DEMO_PRICE,
    NORTHWIND_PRICE,
    FakeProvider,
    TakesTurns,
    add_budget,
    answers_with,
    budget_money,
    make_settings,
    query_rows,
    run_sql,
    running_gateway,
    send,
    sign_up,
)
from tests.test_next_try import (
    assert_nothing_is_held_and_spent_is_what_the_tries_cost,
    only_request,
    reserve_of,
    tries_of,
)


@pytest.fixture
async def key(engine, app_key):
    """The seeded app, with a budget at Northwind's backup too."""
    await add_budget(engine, "openai")
    return app_key


def breaks_off(*chunks: ProviderChunk) -> FakeProvider:
    return FakeProvider(*chunks, error=ProviderError("it broke off", "too_fast"))  # not tried again


async def test_each_provider_is_paid_for_its_own_part_and_the_app_gets_only_the_backups_words(engine, key):
    northwind = NorthwindProvider()
    northwind.mode = "stops_halfway"
    settings = make_settings(reply_timeouts=ReplyTimeouts(silence=0.2))
    async with running_gateway(settings, providers={"northwind": northwind, "openai": answers_with(1000, 200)}) as client:
        response = await send(client, key)
        await sign_up(client)
        opened = (await client.get(f"/api/requests/{response.json()['id']}")).json()

    assert (response.status_code, response.json()["choices"][0]["message"]["content"]) == (200, "ok")
    assert await only_request(engine) == ("done", None, "ok")
    first, second = opened["parts"]
    # "Hi" is 1 token, and "Northwind AI" 3.
    assert (first["provider"], first["input"]["tokens"], first["output"]["tokens"]) == ("northwind", 1, 3)
    assert (first["total"]["real"], second["total"]["real"]) == ("0.0000013", "0.00018")
    assert opened["real_cost"] == "0.0001813"
    assert await budget_money(engine, "northwind") == (Decimal("0.0000013"), 0)
    assert await budget_money(engine, "openai") == (Decimal("0.00018"), 0)
    assert reserve_of("northwind-1") > Decimal("0.0000013")


async def test_with_demo_prices_the_budget_pays_the_demo_cost(engine, key):
    providers = {"northwind": breaks_off(ProviderChunk(text="four")), "openai": answers_with(1, 1)}
    async with running_gateway(make_settings(price_list="demo"), providers=providers) as client:
        assert (await send(client, key)).status_code == 200

    assert await budget_money(engine, "northwind") == (DEMO_PRICE.cost(1, 1), 0)


@pytest.mark.parametrize(
    ("chunks", "tokens"),
    [
        ([ProviderChunk(text="four"), ProviderChunk(text="5")], (2, 2)),
        ([ProviderChunk(tokens_in=7), ProviderChunk(text="four5")], (7, 2)),
        ([ProviderChunk(text="four5", tokens_out=9)], (2, 9)),
        ([ProviderChunk(text="four5", tokens_in=0, tokens_out=0)], (0, 0)),  # told, so not estimated
        ([ProviderChunk(tokens_in=7)], (0, 0)),  # nothing was written
    ],
)
async def test_what_the_provider_told_counts_and_the_rest_is_estimated(engine, key, chunks, tokens):
    providers = {"northwind": breaks_off(*chunks), "openai": answers_with(1, 1)}
    async with running_gateway(providers=providers) as client:
        await send(client, key, "Hello")  # 5 characters

    [saved, _] = await query_rows(engine, "SELECT input_tokens, output_tokens FROM request_attempts ORDER BY id")
    assert saved == tokens
    assert await budget_money(engine, "northwind") == (NORTHWIND_PRICE.cost(*tokens), 0)


@pytest.mark.parametrize(
    "chunk", [ProviderChunk(text="long" * 10_000), ProviderChunk(text="a", tokens_in=10**6, tokens_out=10**6)]
)
async def test_half_a_reply_never_costs_more_than_was_reserved(engine, key, chunk):
    reserved = reserve_of("northwind-1")
    # It's all the money there is at Northwind, the first budget.
    await run_sql(engine, "UPDATE budget_months SET added_amount = :one WHERE id = 1", one=reserved)
    providers = {"northwind": breaks_off(chunk), "openai": answers_with(1, 1)}
    async with running_gateway(providers=providers) as client:
        assert (await send(client, key)).status_code == 200

    spent, held = await budget_money(engine, "northwind")
    assert 0 < spent <= reserved
    assert held == 0
    await assert_nothing_is_held_and_spent_is_what_the_tries_cost(engine)


async def test_every_try_that_wrote_something_is_paid_for_also_if_nobody_answers(engine, key):
    half = ProviderChunk(text="four")
    hiccup = FakeProvider(half, error=ProviderError("connection lost"))
    providers = {"northwind": TakesTurns(hiccup, hiccup), "openai": breaks_off(half)}
    async with running_gateway(providers=providers) as client:
        response = await send(client, key)

    assert response.status_code == 502
    one = NORTHWIND_PRICE.cost(1, 1)
    assert await tries_of(engine) == [
        ("northwind", "hiccup", one), ("northwind", "hiccup", one), ("openai", "too_fast", one),
    ]
    assert await budget_money(engine, "northwind") == (2 * one, 0)
    assert await budget_money(engine, "openai") == (one, 0)


async def test_an_app_that_hangs_up_halfway_changes_nothing_about_the_money(engine, key):
    """Only a real server notices that. The request runs to its end, and is saved."""
    halfway, go_on = asyncio.Event(), asyncio.Event()

    class StopsUntilToldToGoOn(FakeProvider):
        async def stream_chat(self, model, messages, max_tokens=500):
            yield ProviderChunk(text="four")
            halfway.set()
            await go_on.wait()
            raise ProviderError("429", "too_fast")

    app = create_app(make_settings(), {"northwind": StopsUntilToldToGoOn(), "openai": answers_with(1000, 200)})
    server = uvicorn.Server(uvicorn.Config(app, port=0, log_config=None))
    serving = asyncio.create_task(server.serve())
    async with asyncio.timeout(20):
        while not server.started:
            await asyncio.sleep(0.01)
        _, writer = await asyncio.open_connection(*server.servers[0].sockets[0].getsockname())
        body = json.dumps({"model": "northwind-1", "messages": [{"role": "user", "content": "Hi"}]})
        writer.write(
            f"POST /v1/chat/completions HTTP/1.1\r\nHost: test\r\nAuthorization: Bearer {key}\r\n"
            f"Content-Length: {len(body)}\r\n\r\n{body}".encode()
        )
        await halfway.wait()
        writer.close()
        await writer.wait_closed()
        while server.server_state.connections:  # until the server knows
            await asyncio.sleep(0.01)
        go_on.set()
        while (await only_request(engine))[0] == "started":
            await asyncio.sleep(0.01)
        server.should_exit = True
        await serving

    assert await only_request(engine) == ("done", None, "ok")
    assert await tries_of(engine) == [
        ("northwind", "too_fast", NORTHWIND_PRICE.cost(1, 1)), ("openai", None, Decimal("0.00018")),
    ]
    await assert_nothing_is_held_and_spent_is_what_the_tries_cost(engine)
