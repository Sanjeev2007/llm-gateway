"""Batch 6, task 13: one part per try, with tokens, prices and the real cost."""
from dataclasses import replace
from decimal import Decimal

from sqlalchemy import text

from app.core.settings import ModelPrice
from app.services.providers.base import ProviderChunk, ProviderError
from tests.helpers import FakeProvider, make_settings, running_gateway, send


def _answers_with(tokens_in: int, tokens_out: int) -> FakeProvider:
    return FakeProvider(ProviderChunk(text="ok"), ProviderChunk(tokens_in=tokens_in, tokens_out=tokens_out))


async def _parts(engine):
    async with engine.connect() as conn:
        return (await conn.execute(text("SELECT * FROM parts ORDER BY id"))).all()


def _settings_with_price(input_price: str, output_price: str):
    settings = make_settings()
    price = ModelPrice(Decimal(input_price), Decimal(output_price))
    northwind = replace(settings.models["northwind-1"], real_price=price)
    return replace(settings, models=settings.models | {"northwind-1": northwind})


async def test_cost_matches_the_sum_worked_out_by_hand(engine, app_key):
    async with running_gateway(_settings_with_price("3", "15"), {"northwind": _answers_with(1000, 200)}) as client:
        await send(client, app_key)
    [part] = await _parts(engine)
    # 1000 x $3/1M = $0.003, 200 x $15/1M = $0.003
    assert part.real_cost == Decimal("0.006")
    assert (part.company, part.model, part.tokens_in, part.tokens_out) == ("northwind", "northwind-1", 1000, 200)
    assert part.failed is False and part.error is None
    assert part.started_at <= part.ended_at


async def test_tiny_cost_keeps_all_its_decimals(engine, app_key):
    async with running_gateway(_settings_with_price("0.10", "0.123456789"), {"northwind": _answers_with(1, 1)}) as client:
        await send(client, app_key)
    [part] = await _parts(engine)
    assert part.real_cost == Decimal("0.000000223456789")


async def test_a_price_change_does_not_change_old_parts(engine, app_key):
    async with running_gateway(_settings_with_price("3", "15"), {"northwind": _answers_with(1000, 200)}) as client:
        await send(client, app_key)
    async with running_gateway(_settings_with_price("30", "150"), {"northwind": _answers_with(1000, 200)}) as client:
        await send(client, app_key)
    old, new = await _parts(engine)
    assert (old.input_price, old.output_price, old.real_cost) == (3, 15, Decimal("0.006"))
    assert (new.input_price, new.output_price, new.real_cost) == (30, 150, Decimal("0.06"))


async def test_a_try_that_wrote_nothing_has_no_model_no_prices_and_zero_cost(engine, app_key):
    fails = FakeProvider(error=ProviderError("500 server error"))
    async with running_gateway(providers={"northwind": fails}) as client:
        await send(client, app_key)
    [part] = await _parts(engine)
    assert (part.failed, part.error) == (True, "500 server error")
    assert (part.model, part.input_price, part.output_price) == (None, None, None)
    assert (part.tokens_in, part.tokens_out, part.real_cost) == (0, 0, 0)


async def test_a_try_that_broke_off_halfway_has_unknown_cost(engine, app_key):
    breaks_off = FakeProvider(ProviderChunk(text="half a"), error=ProviderError("connection lost"))
    async with running_gateway(providers={"northwind": breaks_off}) as client:
        await send(client, app_key)
    [part] = await _parts(engine)
    assert part.failed is True and part.model == "northwind-1"
    assert (part.tokens_in, part.tokens_out, part.real_cost) == (None, None, None)


async def test_refused_requests_have_no_part(engine, app_key):
    async with running_gateway() as client:
        await send(client, "gw_made_up")
        await send(client, app_key, model="no-such-model")
    assert await _parts(engine) == []
