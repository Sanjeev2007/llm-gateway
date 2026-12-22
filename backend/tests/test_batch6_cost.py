"""Batch 6, task 13: one part per try, with tokens, prices and the real cost."""
from decimal import Decimal

from sqlalchemy import text

from app.providers.base import Provider, ProviderChunk, ProviderError
from app.settings import ModelConfig, ModelPrice
from tests.helpers import make_settings, running_gateway, send


class Fixed(Provider):
    """Answers with a set number of tokens."""

    company = "northwind"

    def __init__(self, tokens_in, tokens_out):
        self.tokens = (tokens_in, tokens_out)

    async def stream_chat(self, model, messages, **_):
        yield ProviderChunk(text="ok")
        yield ProviderChunk(tokens_in=self.tokens[0], tokens_out=self.tokens[1])


async def _parts(engine):
    async with engine.connect() as conn:
        return (await conn.execute(text("SELECT * FROM parts ORDER BY id"))).all()


def _settings_with_price(input_price: str, output_price: str):
    settings = make_settings()
    price = ModelPrice(Decimal(input_price), Decimal(output_price))
    models = dict(settings.models)
    models["northwind-1"] = ModelConfig("northwind-1", "northwind", "gpt-4.1-nano", real_price=price, demo_price=price)
    return make_settings(models=models)


async def test_cost_matches_the_sum_worked_out_by_hand(engine, app_key):
    async with running_gateway(_settings_with_price("3", "15"), {"northwind": Fixed(1000, 200)}) as client:
        await send(client, app_key)
    [part] = await _parts(engine)
    # 1000 x $3/1M = $0.003, 200 x $15/1M = $0.003
    assert part.real_cost == Decimal("0.006")
    assert (part.company, part.model, part.tokens_in, part.tokens_out) == ("northwind", "northwind-1", 1000, 200)
    assert part.failed is False and part.error is None
    assert part.started_at <= part.ended_at


async def test_tiny_cost_keeps_all_its_decimals(engine, app_key):
    async with running_gateway(_settings_with_price("0.10", "0.123456789"), {"northwind": Fixed(1, 1)}) as client:
        await send(client, app_key)
    [part] = await _parts(engine)
    assert part.real_cost == Decimal("0.000000223456789")


async def test_a_price_change_does_not_change_old_parts(engine, app_key):
    async with running_gateway(_settings_with_price("3", "15"), {"northwind": Fixed(1000, 200)}) as client:
        await send(client, app_key)
    async with running_gateway(_settings_with_price("30", "150"), {"northwind": Fixed(1000, 200)}) as client:
        await send(client, app_key)
    old, new = await _parts(engine)
    assert (old.input_price, old.output_price, old.real_cost) == (3, 15, Decimal("0.006"))
    assert (new.input_price, new.output_price, new.real_cost) == (30, 150, Decimal("0.06"))


async def test_a_try_that_wrote_nothing_has_no_model_no_prices_and_zero_cost(engine, app_key):
    class Fails(Provider):
        company = "northwind"

        async def stream_chat(self, model, messages, **_):
            raise ProviderError("500 server error")
            yield

    async with running_gateway(providers={"northwind": Fails()}) as client:
        await send(client, app_key)
    [part] = await _parts(engine)
    assert (part.failed, part.error) == (True, "500 server error")
    assert (part.model, part.input_price, part.output_price) == (None, None, None)
    assert (part.tokens_in, part.tokens_out, part.real_cost) == (0, 0, 0)


async def test_a_try_that_broke_off_halfway_has_unknown_cost(engine, app_key):
    class BreaksOff(Provider):
        company = "northwind"

        async def stream_chat(self, model, messages, **_):
            yield ProviderChunk(text="half a")
            raise ProviderError("connection lost")

    async with running_gateway(providers={"northwind": BreaksOff()}) as client:
        await send(client, app_key)
    [part] = await _parts(engine)
    assert part.failed is True and part.model == "northwind-1"
    assert (part.tokens_in, part.tokens_out, part.real_cost) == (None, None, None)


async def test_refused_requests_have_no_part(engine, app_key):
    async with running_gateway() as client:
        await send(client, "gw_made_up")
        await send(client, app_key, model="no-such-model")
    assert await _parts(engine) == []
