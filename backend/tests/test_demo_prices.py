"""Task 21: Demo price list charges demo cost and records both costs on the attempt (US-05)."""
from decimal import Decimal
from pathlib import Path

from fastapi.routing import APIRoute
from sqlalchemy import text

from app.core.settings import load_settings
from app.services.budgets import max_request_cost
from app.services.providers.base import ProviderChunk, ProviderError
from tests.conftest import TEST_DATABASE_URL
from tests.helpers import (
    FakeProvider,
    answers_with,
    budget_money,
    make_settings,
    running_gateway,
    send,
    write_settings_file,
)

PRICES_AND_COSTS = "input_price_per_million, output_price_per_million, real_cost, demo_cost"


async def test_demo_price_list_saves_both_costs_and_charges_demo_cost(engine, app_key, tmp_path: Path):
    settings = load_settings(write_settings_file(tmp_path, database_url=TEST_DATABASE_URL, price_list="demo"))
    async with running_gateway(settings, {"northwind": answers_with(1000, 200)}) as client:
        response = await send(client, app_key, "Hi")

    assert response.status_code == 200
    async with engine.connect() as conn:
        attempt = (
            await conn.execute(text(f"SELECT {PRICES_AND_COSTS} FROM request_attempts"))
        ).one()
        spent, reserved = (await conn.execute(text("SELECT spent_amount, reserved_amount FROM budget_months"))).one()
        reserved_amount = await conn.scalar(text("SELECT reserved_amount FROM request_attempts"))

    # 1000 x $0.10/1M + 200 x $0.40/1M = $0.00018 real; demo is 500x = $0.09.
    assert attempt.real_cost == Decimal("0.00018")
    assert attempt.demo_cost == attempt.real_cost * 500
    assert (attempt.input_price_per_million, attempt.output_price_per_million) == (Decimal("0.10"), Decimal("0.40"))
    assert spent == attempt.demo_cost
    assert reserved == 0

    model = settings.models["northwind-1"]
    messages = [{"role": "user", "content": "Hi"}]
    assert reserved_amount == max_request_cost(model, messages, 500, "demo")
    assert reserved_amount == max_request_cost(model, messages, 500, "real") * 500


async def test_real_price_list_leaves_demo_cost_empty_and_charges_real_cost(engine, app_key):
    settings = make_settings(price_list="real")
    async with running_gateway(settings, {"northwind": answers_with(1000, 200)}) as client:
        response = await send(client, app_key, "Hi")

    assert response.status_code == 200
    async with engine.connect() as conn:
        real_cost, demo_cost = (await conn.execute(text("SELECT real_cost, demo_cost FROM request_attempts"))).one()
        spent, reserved = (await conn.execute(text("SELECT spent_amount, reserved_amount FROM budget_months"))).one()
        reserved_amount = await conn.scalar(text("SELECT reserved_amount FROM request_attempts"))

    assert real_cost == Decimal("0.00018")
    assert demo_cost is None
    assert spent == real_cost
    assert reserved == 0
    assert reserved_amount == max_request_cost(
        settings.models["northwind-1"], [{"role": "user", "content": "Hi"}], 500, "real"
    )


async def test_budget_that_fits_real_price_refuses_demo_price_request(engine, app_key):
    settings = make_settings(price_list="demo")
    real_reserve = max_request_cost(settings.models["northwind-1"], [{"role": "user", "content": "Hi"}], 500, "real")
    async with engine.begin() as conn:
        await conn.execute(text("UPDATE budget_months SET added_amount = :a"), {"a": real_reserve * 2})

    demo_spy = FakeProvider()
    async with running_gateway(settings, {"northwind": demo_spy}) as client:
        refused = await send(client, app_key, "Hi")

    assert refused.status_code == 402
    assert refused.json()["error"]["type"] == "over_budget"
    assert demo_spy.called is False

    # The same budget is plenty when running on the real price list.
    async with running_gateway(make_settings(price_list="real"), {"northwind": answers_with(10, 10)}) as client:
        passed = await send(client, app_key, "Hi")

    assert passed.status_code == 200


async def test_failed_try_before_writing_has_zero_demo_cost_on_demo_and_empty_on_real(engine, app_key):
    fails = FakeProvider(error=ProviderError("400 unknown role", "written_wrong"))  # tried once
    async with running_gateway(make_settings(price_list="demo"), {"northwind": fails}) as client:
        demo_res = await send(client, app_key, "Hi")
    async with running_gateway(make_settings(price_list="real"), {"northwind": fails}) as client:
        real_res = await send(client, app_key, "Hi")

    assert (demo_res.status_code, real_res.status_code) == (400, 400)
    async with engine.connect() as conn:
        demo_try, real_try = (
            await conn.execute(
                text(f"SELECT model_name, {PRICES_AND_COSTS} FROM request_attempts ORDER BY id")
            )
        ).all()
        spent, reserved = (await conn.execute(text("SELECT spent_amount, reserved_amount FROM budget_months"))).one()

    assert demo_try.model_name is None
    assert (demo_try.input_price_per_million, demo_try.output_price_per_million) == (None, None)
    assert demo_try.real_cost == Decimal(0)
    assert demo_try.demo_cost == Decimal(0) and demo_try.demo_cost is not None
    assert real_try.real_cost == Decimal(0)
    assert real_try.demo_cost is None
    assert (spent, reserved) == (0, 0)


async def test_failed_try_after_writing_words_has_both_costs_on_demo_and_its_budget_pays_the_demo_one(engine, app_key):
    breaks_off = FakeProvider(ProviderChunk(text="half a"), error=ProviderError("400 unknown role", "written_wrong"))
    async with running_gateway(make_settings(price_list="demo"), {"northwind": breaks_off}) as client:
        response = await send(client, app_key, "Hi")

    assert response.status_code == 400
    async with engine.connect() as conn:
        real_cost, demo_cost = (await conn.execute(text("SELECT real_cost, demo_cost FROM request_attempts"))).one()

    # 1 token in and 2 out, estimated.
    assert (real_cost, demo_cost) == (Decimal("0.0000009"), Decimal("0.00045"))
    assert await budget_money(engine, "northwind") == (demo_cost, 0)


async def test_no_route_can_change_price_list_while_running():
    async with running_gateway(make_settings(price_list="real")) as client:
        api_paths = [route.path for route in client.app.routes if isinstance(route, APIRoute)]
        assert not any("price" in path or "settings" in path for path in api_paths)

        for method, path in (
            ("PUT", "/api/settings/price-list"),
            ("POST", "/api/price-list"),
            ("PATCH", "/api/settings"),
        ):
            response = await client.request(method, path, json={"price_list": "demo"})
            assert response.status_code == 404

        assert client.app.state.settings.price_list == "real"
