"""Task 19: Settle after the reply in one atomic database step (ACID)."""
import asyncio
from decimal import Decimal

import pytest
from sqlalchemy import text

from app.services import gateway
from app.services.budgets import max_request_cost
from app.services.providers.base import Provider, ProviderChunk, ProviderError
from tests.helpers import FakeProvider, make_settings, mark_down, running_gateway, send


async def test_settle_charges_exact_cost_and_releases_reserved(engine, app_key):
    fake = FakeProvider(ProviderChunk(text="hello", tokens_in=123, tokens_out=456))
    async with running_gateway(providers={"northwind": fake}) as client:
        response = await send(client, app_key, "Hi")

    assert response.status_code == 200
    async with engine.connect() as conn:
        attempt_cost = await conn.scalar(text("SELECT real_cost FROM request_attempts"))
        spent, reserved = (await conn.execute(text("SELECT spent_amount, reserved_amount FROM budget_months"))).one()
        status = await conn.scalar(text("SELECT status FROM requests"))

    assert status == "done"
    assert attempt_cost > 0
    assert spent == attempt_cost
    assert reserved == 0


async def test_sum_of_request_log_costs_equals_spent(engine, app_key):
    async with running_gateway() as client:
        for prompt in ("Hi", "Tell me about diabetes treatments", "Short note"):
            assert (await send(client, app_key, prompt)).status_code == 200

    async with engine.connect() as conn:
        logged_total = await conn.scalar(text("SELECT sum(real_cost) FROM request_attempts"))
        spent, reserved = (await conn.execute(text("SELECT spent_amount, reserved_amount FROM budget_months"))).one()

    assert logged_total > 0
    assert spent == logged_total
    assert reserved == 0


async def test_forced_error_mid_settle_saves_neither_half(engine, app_key, monkeypatch):
    async def boom(*args, **kwargs):
        raise RuntimeError("simulated crash during settle")

    monkeypatch.setattr(gateway, "finish_request", boom)

    fake = FakeProvider(ProviderChunk(text="hello", tokens_in=10, tokens_out=20))
    async with running_gateway(providers={"northwind": fake}) as client:
        with pytest.raises(RuntimeError, match="simulated crash during settle"):
            await send(client, app_key, "Hi")

    async with engine.connect() as conn:
        spent, reserved = (await conn.execute(text("SELECT spent_amount, reserved_amount FROM budget_months"))).one()
        req_status = await conn.scalar(text("SELECT status FROM requests"))
        attempt = (await conn.execute(text("SELECT reserved_amount, real_cost, ended_at FROM request_attempts"))).one()

    assert spent == 0
    assert reserved == attempt.reserved_amount and reserved > 0
    assert req_status == "started"
    assert (attempt.real_cost, attempt.ended_at) == (None, None)


async def test_failed_request_releases_all_reserved_money(engine, app_key):
    failing = FakeProvider(error=ProviderError("500 server error"))
    async with running_gateway(providers={"northwind": failing}) as client:
        await mark_down(client, "openai")  # the backup
        response = await send(client, app_key, "Hi")

    assert response.status_code == 502
    async with engine.connect() as conn:
        spent, reserved = (await conn.execute(text("SELECT spent_amount, reserved_amount FROM budget_months"))).one()
        status = await conn.scalar(text("SELECT status FROM requests"))
        attempts = (await conn.execute(text("SELECT is_failed, real_cost FROM request_attempts"))).all()

    assert status == "failed"
    assert attempts == [(True, 0), (True, 0)]  # tried twice
    assert spent == 0
    assert reserved == 0


async def test_retry_after_waiting_request_finishes_and_releases_extra_succeeds(engine, app_key):
    settings = make_settings()
    one_cost = max_request_cost(settings.models["northwind-1"], [{"role": "user", "content": "Hi"}], 500)
    # Enough to reserve one request, plus a little extra so after settling the tiny real cost a second fits.
    async with engine.begin() as conn:
        await conn.execute(text("UPDATE budget_months SET added_amount = :a"), {"a": one_cost * Decimal("1.1")})

    first_started = asyncio.Event()
    release_first = asyncio.Event()

    class HoldFirstOnly(Provider):
        def __init__(self) -> None:
            self.calls = 0

        async def stream_chat(self, model, messages, max_tokens=500):
            self.calls += 1
            if self.calls == 1:
                first_started.set()
                await release_first.wait()
            yield ProviderChunk(text="ok", tokens_in=5, tokens_out=2)

    async with running_gateway(providers={"northwind": HoldFirstOnly()}) as client:
        first_task = asyncio.create_task(send(client, app_key, "Hi"))
        await asyncio.wait_for(first_started.wait(), timeout=5)

        # While first is waiting, second is refused.
        refused = await send(client, app_key, "Hi")
        assert refused.status_code == 402

        release_first.set()
        assert (await first_task).status_code == 200

        # Once first settled and released its unused reserve, retrying succeeds.
        retried = await send(client, app_key, "Hi")
        assert retried.status_code == 200


async def test_real_cost_above_reserved_charges_full_cost_and_releases_reserved(engine, app_key):
    settings = make_settings()
    one_cost = max_request_cost(settings.models["northwind-1"], [{"role": "user", "content": "Hi"}], 500)
    async with engine.begin() as conn:
        await conn.execute(text("UPDATE budget_months SET added_amount = :a"), {"a": one_cost})

    # Provider reports far more tokens than reserved: real cost exceeds added, left goes slightly below $0.
    expensive = FakeProvider(ProviderChunk(text="huge", tokens_in=10_000, tokens_out=10_000))
    async with running_gateway(providers={"northwind": expensive}) as client:
        response = await send(client, app_key, "Hi")

    assert response.status_code == 200
    async with engine.connect() as conn:
        month = await conn.execute(text("SELECT added_amount, spent_amount, reserved_amount FROM budget_months"))
        added, spent, reserved = month.one()
        attempt_cost = await conn.scalar(text("SELECT real_cost FROM request_attempts"))

    assert spent == attempt_cost
    assert reserved == 0
    assert added - spent < 0
