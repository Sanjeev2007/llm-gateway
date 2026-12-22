"""Task 18: Check and reserve in one atomic database step (ACID)."""
import asyncio
from decimal import Decimal

from sqlalchemy import text

from app.budgets import max_request_cost
from app.providers.base import Provider, ProviderChunk
from app.settings import DEFAULT_SETTINGS_PATH, load_settings
from scripts.seed import seed
from tests.helpers import FakeProvider, running_gateway, send


class HoldingProvider(Provider):
    """Pauses each reply until released, so we can check reserved money while requests are waiting."""

    def __init__(self, expected_waiting: int) -> None:
        self.expected_waiting = expected_waiting
        self.waiting = 0
        self.all_waiting = asyncio.Event()
        self.release = asyncio.Event()

    async def stream_chat(self, model: str, messages: list[dict[str, str]], max_tokens: int = 500):
        self.waiting += 1
        if self.waiting >= self.expected_waiting:
            self.all_waiting.set()
        await self.release.wait()
        yield ProviderChunk(text="ok", tokens_in=5, tokens_out=1)


async def _set_northwind_budget(engine, added: Decimal, monthly_amount: Decimal | None = None) -> None:
    async with engine.begin() as conn:
        await conn.execute(text("UPDATE budget_months SET added = :a, carried_over = 0, spent = 0, reserved = 0"), {"a": added})
        if monthly_amount is not None:
            await conn.execute(text("UPDATE budgets SET monthly_amount = :m"), {"m": monthly_amount})


async def test_two_requests_at_the_same_moment_with_money_for_one(engine, app_key):
    settings = load_settings(DEFAULT_SETTINGS_PATH)
    one_cost = max_request_cost(settings.models["northwind-1"], [{"role": "user", "content": "Hi"}], 500)
    # Exactly enough for one request, not two.
    await _set_northwind_budget(engine, one_cost)

    provider = HoldingProvider(expected_waiting=1)
    async with running_gateway(providers={"northwind": provider}) as client:
        tasks = [asyncio.create_task(send(client, app_key, "Hi")) for _ in range(2)]
        await asyncio.wait_for(provider.all_waiting.wait(), timeout=5)
        # Let the second request finish hitting the lock and getting refused while the first is still waiting.
        done, pending = await asyncio.wait(tasks, timeout=5, return_when=asyncio.FIRST_COMPLETED)
        assert len(done) == 1
        assert len(pending) == 1

        # While the winner is waiting, reserved on the month equals the waiting request's reserved amount.
        async with engine.connect() as conn:
            month_reserved = await conn.scalar(text("SELECT reserved FROM budget_months"))
            started_rows = (
                await conn.execute(
                    text("SELECT reserved_amount, budget_month_id FROM requests WHERE status = 'started'")
                )
            ).all()
            month_id = await conn.scalar(text("SELECT id FROM budget_months"))
        assert len(started_rows) == 1
        assert started_rows[0] == (one_cost, month_id)
        assert month_reserved == one_cost

        provider.release.set()
        responses = await asyncio.gather(*tasks)

    statuses = sorted(r.status_code for r in responses)
    assert statuses == [200, 402]

    refused = next(r for r in responses if r.status_code == 402).json()["error"]
    assert refused["type"] == "over_budget"
    assert refused["message"] == "over budget for Northwind AI"
    assert "OpenAI" in refused["hint"]
    assert "Anthropic" in refused["hint"]
    assert "Northwind" not in refused["hint"]
    assert refused["request_id"].startswith("survey-chat_")

    async with engine.connect() as conn:
        refused_row = (
            await conn.execute(
                text("SELECT status, reason, reserved_amount, budget_month_id FROM requests WHERE request_id = :id"),
                {"id": refused["request_id"]},
            )
        ).one()
        assert refused_row == ("refused", "over budget for Northwind AI", None, None)


async def test_twenty_requests_at_once_never_overspend_budget(engine, app_key):
    settings = load_settings(DEFAULT_SETTINGS_PATH)
    one_cost = max_request_cost(settings.models["northwind-1"], [{"role": "user", "content": "Hi"}], 500)
    allow_count = 5
    await _set_northwind_budget(engine, one_cost * allow_count)

    provider = HoldingProvider(expected_waiting=allow_count)
    async with running_gateway(providers={"northwind": provider}) as client:
        tasks = [asyncio.create_task(send(client, app_key, "Hi")) for _ in range(20)]
        await asyncio.wait_for(provider.all_waiting.wait(), timeout=5)
        # Wait until all 15 over-budget requests have been refused while the 5 winners are still held.
        pending = set(tasks)
        deadline = asyncio.get_running_loop().time() + 5
        while len(pending) > allow_count:
            remaining = deadline - asyncio.get_running_loop().time()
            assert remaining > 0
            _, pending = await asyncio.wait(pending, timeout=remaining, return_when=asyncio.FIRST_COMPLETED)

        async with engine.connect() as conn:
            waiting_reserved = await conn.scalar(text("SELECT reserved FROM budget_months"))
            started_reserved = await conn.scalar(
                text("SELECT coalesce(sum(reserved_amount), 0) FROM requests WHERE status = 'started'")
            )
            assert waiting_reserved == one_cost * allow_count
            assert started_reserved == waiting_reserved

        provider.release.set()
        responses = await asyncio.gather(*tasks)

    ok_count = sum(1 for r in responses if r.status_code == 200)
    refused_count = sum(1 for r in responses if r.status_code == 402)
    assert (ok_count, refused_count) == (allow_count, 20 - allow_count)

    async with engine.connect() as conn:
        month_reserved, month_spent = (await conn.execute(text("SELECT reserved, spent FROM budget_months"))).one()
        assert month_reserved == 0
        assert month_spent <= one_cost * allow_count


async def test_app_with_no_budget_gets_no_budget_error(engine, app_key):
    async with engine.begin() as conn:
        await conn.execute(text("DELETE FROM budget_months"))
        await conn.execute(text("DELETE FROM budgets"))

    spy = FakeProvider()
    async with running_gateway(providers={"northwind": spy}) as client:
        response = await send(client, app_key, "Hi")

    assert response.status_code == 402
    error = response.json()["error"]
    assert error["type"] == "no_budget"
    assert error["message"] == "no budget for Northwind AI"
    assert "hint" not in error
    assert spy.called is False

    async with engine.connect() as conn:
        row = (
            await conn.execute(
                text("SELECT status, reason, reserved_amount, budget_month_id FROM requests WHERE request_id = :id"),
                {"id": error["request_id"]},
            )
        ).one()
        assert row == ("refused", "no budget for Northwind AI", None, None)


async def test_zero_monthly_and_nothing_left_gets_no_budget_error(engine, app_key):
    await _set_northwind_budget(engine, Decimal(0), monthly_amount=Decimal(0))

    async with running_gateway() as client:
        response = await send(client, app_key, "Hi")

    assert response.status_code == 402
    assert response.json()["error"]["type"] == "no_budget"
    assert response.json()["error"]["message"] == "no budget for Northwind AI"


async def test_over_budget_does_not_affect_other_apps_or_other_companies(engine, app_key, key_secret):
    other_app_key = await seed(engine, "Other app")

    # Empty Survey chat's Northwind budget, and give Survey chat an OpenAI budget instead.
    async with engine.begin() as conn:
        survey_id = await conn.scalar(text("SELECT id FROM apps WHERE name = 'Survey chat'"))
        await conn.execute(
            text(
                "UPDATE budget_months SET added = 0 "
                "WHERE budget_id = (SELECT id FROM budgets WHERE app_id = :a AND company = 'northwind')"
            ),
            {"a": survey_id},
        )
        await conn.execute(text("INSERT INTO companies (name) VALUES ('openai') ON CONFLICT DO NOTHING"))
        openai_budget_id = await conn.scalar(
            text("INSERT INTO budgets (app_id, company, monthly_amount) VALUES (:a, 'openai', 50) RETURNING id"),
            {"a": survey_id},
        )
        await conn.execute(
            text("INSERT INTO budget_months (budget_id, starts_on, added) VALUES (:b, CURRENT_DATE, 50)"),
            {"b": openai_budget_id},
        )

    openai_fake = FakeProvider(ProviderChunk(text="from openai", tokens_in=3, tokens_out=2))
    async with running_gateway(providers={"northwind": FakeProvider(), "openai": openai_fake}) as client:
        blocked = await send(client, app_key, "Hi", model="northwind-1")
        other_app_ok = await send(client, other_app_key, "Hi", model="northwind-1")
        other_company_ok = await send(client, app_key, "Hi", model="gpt-6-luna")

    assert blocked.status_code == 402
    assert blocked.json()["error"]["message"] == "over budget for Northwind AI"
    assert other_app_ok.status_code == 200
    assert other_company_ok.status_code == 200


async def test_over_budget_for_openai_suggests_anthropic_only(engine, app_key):
    async with engine.begin() as conn:
        survey_id = await conn.scalar(text("SELECT id FROM apps WHERE name = 'Survey chat'"))
        await conn.execute(text("INSERT INTO companies (name) VALUES ('openai') ON CONFLICT DO NOTHING"))
        budget_id = await conn.scalar(
            text("INSERT INTO budgets (app_id, company, monthly_amount) VALUES (:a, 'openai', 50) RETURNING id"),
            {"a": survey_id},
        )
        await conn.execute(
            text("INSERT INTO budget_months (budget_id, starts_on, added) VALUES (:b, CURRENT_DATE, 0)"),
            {"b": budget_id},
        )

    async with running_gateway(providers={"openai": FakeProvider()}) as client:
        response = await send(client, app_key, "Hi", model="gpt-6-luna")

    assert response.status_code == 402
    error = response.json()["error"]
    assert error["message"] == "over budget for OpenAI"
    assert error["hint"] == "You can choose another company: Anthropic."
