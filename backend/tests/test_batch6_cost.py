"""Batch 6, task 13: one attempt per try, with tokens, prices and the real cost."""
from dataclasses import replace
from datetime import date
from decimal import Decimal

from sqlalchemy import text

from app.core.settings import ModelPrice
from app.services.providers.base import ProviderChunk, ProviderError
from tests.helpers import ATTEMPTS, FakeProvider, make_settings, running_gateway, send


def _answers_with(tokens_in: int, tokens_out: int) -> FakeProvider:
    return FakeProvider(ProviderChunk(text="ok"), ProviderChunk(tokens_in=tokens_in, tokens_out=tokens_out))


async def _attempts(engine):
    async with engine.connect() as conn:
        return (await conn.execute(text(f"{ATTEMPTS} ORDER BY a.id"))).all()


def _settings_with_price(input_price: str, output_price: str):
    settings = make_settings()
    price = ModelPrice(Decimal(input_price), Decimal(output_price))
    northwind = replace(settings.models["northwind-1"], real_price=price)
    return replace(settings, models=settings.models | {"northwind-1": northwind})


async def test_cost_matches_the_sum_worked_out_by_hand(engine, app_key):
    async with running_gateway(_settings_with_price("3", "15"), {"northwind": _answers_with(1000, 200)}) as client:
        await send(client, app_key)
    [attempt] = await _attempts(engine)
    # 1000 x $3/1M = $0.003, 200 x $15/1M = $0.003
    assert attempt.real_cost == Decimal("0.006")
    assert (attempt.provider, attempt.model_name) == ("northwind", "northwind-1")
    assert (attempt.input_tokens, attempt.output_tokens) == (1000, 200)
    assert attempt.is_failed is False and attempt.error_message is None
    assert attempt.created_at <= attempt.ended_at


async def test_a_try_has_its_times_from_the_gateways_clock(engine, app_key):
    day = date(2027, 1, 15)
    async with running_gateway(make_settings(test_today=day)) as client:
        await send(client, app_key)
    [attempt] = await _attempts(engine)
    assert [time.astimezone().date() for time in (attempt.created_at, attempt.ended_at)] == [day, day]


async def test_tiny_cost_keeps_all_its_decimals(engine, app_key):
    async with running_gateway(_settings_with_price("0.10", "0.123456789"), {"northwind": _answers_with(1, 1)}) as client:
        await send(client, app_key)
    [attempt] = await _attempts(engine)
    assert attempt.real_cost == Decimal("0.000000223456789")


async def test_a_price_change_does_not_change_old_attempts(engine, app_key):
    async with running_gateway(_settings_with_price("3", "15"), {"northwind": _answers_with(1000, 200)}) as client:
        await send(client, app_key)
    async with running_gateway(_settings_with_price("30", "150"), {"northwind": _answers_with(1000, 200)}) as client:
        await send(client, app_key)
    old, new = await _attempts(engine)
    assert (old.input_price_per_million, old.output_price_per_million, old.real_cost) == (3, 15, Decimal("0.006"))
    assert (new.input_price_per_million, new.output_price_per_million, new.real_cost) == (30, 150, Decimal("0.06"))


async def test_a_try_that_wrote_nothing_has_no_model_no_prices_and_zero_cost(engine, app_key):
    fails = FakeProvider(error=ProviderError("500 server error"))
    async with running_gateway(providers={"northwind": fails}) as client:
        await send(client, app_key)
    [attempt] = await _attempts(engine)
    assert (attempt.is_failed, attempt.error_message) == (True, "500 server error")
    assert attempt.model_name is None
    assert (attempt.input_price_per_million, attempt.output_price_per_million) == (None, None)
    assert (attempt.input_tokens, attempt.output_tokens, attempt.real_cost) == (0, 0, 0)


async def test_a_try_that_broke_off_halfway_has_unknown_cost(engine, app_key):
    breaks_off = FakeProvider(ProviderChunk(text="half a"), error=ProviderError("connection lost"))
    async with running_gateway(providers={"northwind": breaks_off}) as client:
        await send(client, app_key)
    [attempt] = await _attempts(engine)
    assert attempt.is_failed is True and attempt.model_name == "northwind-1"
    assert (attempt.input_tokens, attempt.output_tokens, attempt.real_cost) == (None, None, None)


async def test_refused_requests_have_no_part(engine, app_key):
    async with running_gateway() as client:
        await send(client, "gw_made_up")
        await send(client, app_key, model="no-such-model")
    assert await _attempts(engine) == []
