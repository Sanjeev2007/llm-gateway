"""Task 16: Budgets and Budget months tables, their rules and the seed."""
from datetime import date
from decimal import Decimal

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from app.core.clock import Clock
from scripts.seed import SEED_ALERT_AMOUNT, SEED_MONTHLY_AMOUNT, seed


async def _add_app_and_provider(conn, app_name: str = "App 1", provider: str = "northwind") -> int:
    await conn.execute(text("INSERT INTO ai_providers (name) VALUES (:c) ON CONFLICT DO NOTHING"), {"c": provider})
    return await conn.scalar(text("INSERT INTO apps (name) VALUES (:n) RETURNING id"), {"n": app_name})


async def _add_budget(conn, app_id: int, provider: str = "northwind", monthly: str = "50") -> int:
    return await conn.scalar(
        text(
            "INSERT INTO budgets (app_id, ai_provider_id, monthly_amount)"
            " VALUES (:a, (SELECT id FROM ai_providers WHERE name = :c), :m) RETURNING id"
        ),
        {"a": app_id, "c": provider, "m": Decimal(monthly)},
    )


async def test_second_budget_for_same_app_and_provider_is_refused(engine):
    async with engine.begin() as conn:
        app_id = await _add_app_and_provider(conn)
        await conn.execute(text("INSERT INTO ai_providers (name) VALUES ('openai')"))
        await _add_budget(conn, app_id, "northwind")
        # Another provider for the same app is allowed.
        await _add_budget(conn, app_id, "openai")

    with pytest.raises(IntegrityError):
        async with engine.begin() as conn:
            await _add_budget(conn, app_id, "northwind")


async def test_second_month_with_same_start_date_is_refused(engine):
    async with engine.begin() as conn:
        app_id = await _add_app_and_provider(conn)
        budget_id = await _add_budget(conn, app_id)
        await conn.execute(
            text("INSERT INTO budget_months (budget_id, month_starts_on, added_amount) VALUES (:b, :d, 50)"),
            {"b": budget_id, "d": date(2026, 12, 15)},
        )
        # A later month for the same budget is allowed.
        await conn.execute(
            text("INSERT INTO budget_months (budget_id, month_starts_on, added_amount) VALUES (:b, :d, 50)"),
            {"b": budget_id, "d": date(2027, 1, 15)},
        )

    with pytest.raises(IntegrityError):
        async with engine.begin() as conn:
            await conn.execute(
                text("INSERT INTO budget_months (budget_id, month_starts_on, added_amount) VALUES (:b, :d, 50)"),
                {"b": budget_id, "d": date(2026, 12, 15)},
            )


async def test_budget_and_month_require_existing_parents_and_keep_all_decimals(engine):
    with pytest.raises(IntegrityError):
        async with engine.begin() as conn:
            await conn.execute(text("INSERT INTO ai_providers (name) VALUES ('northwind')"))
            await _add_budget(conn, app_id=999)

    with pytest.raises(IntegrityError):
        async with engine.begin() as conn:
            app_id = await conn.scalar(text("INSERT INTO apps (name) VALUES ('App 1') RETURNING id"))
            await _add_budget(conn, app_id, provider="no_such_provider")

    with pytest.raises(IntegrityError):
        async with engine.begin() as conn:
            await conn.execute(
                text("INSERT INTO budget_months (budget_id, month_starts_on, added_amount) VALUES (999, :d, 50)"),
                {"d": date(2026, 12, 15)},
            )

    tiny = Decimal("0.000000223456789")
    async with engine.begin() as conn:
        app_id = await _add_app_and_provider(conn, "Tiny app")
        budget_id = await _add_budget(conn, app_id)
        await conn.execute(
            text(
                "INSERT INTO budget_months (budget_id, month_starts_on, added_amount, spent_amount)"
                " VALUES (:b, :d, 1, :s)"
            ),
            {"b": budget_id, "d": date(2026, 12, 15), "s": tiny},
        )
        month = (await conn.execute(text("SELECT * FROM budget_months"))).one()
    assert (month.carried_over_amount, month.spent_amount) == (0, tiny)
    assert (month.reserved_amount, month.is_alert_sent) == (0, False)


async def test_seed_creates_northwind_budget_and_first_month(engine, key_secret):
    today = Clock().now().date()
    await seed(engine, "Survey chat")

    async with engine.connect() as conn:
        [app_id] = (await conn.scalars(text("SELECT id FROM apps WHERE name = 'Survey chat'"))).all()
        [budget] = (
            await conn.execute(text("SELECT b.*, p.name FROM budgets b JOIN ai_providers p ON p.id = ai_provider_id"))
        ).all()
        [month] = (await conn.execute(text("SELECT * FROM budget_months"))).all()

    assert (budget.app_id, budget.name) == (app_id, "northwind")
    assert (budget.monthly_amount, budget.alert_below_amount) == (SEED_MONTHLY_AMOUNT, SEED_ALERT_AMOUNT)
    assert (month.budget_id, month.month_starts_on, month.added_amount) == (budget.id, today, SEED_MONTHLY_AMOUNT)
    assert (month.carried_over_amount, month.spent_amount) == (0, 0)
    assert (month.reserved_amount, month.is_alert_sent) == (0, False)

    # Seeding a second app when 'northwind' is already in the table works cleanly too.
    await seed(engine, "Other app")
    async with engine.connect() as conn:
        assert await conn.scalar(text("SELECT count(*) FROM budgets")) == 2
        assert await conn.scalar(text("SELECT count(*) FROM budget_months")) == 2
