"""Seed (test helper): add one app with a working key and a Northwind budget, and print the key.

Run from backend/:  uv run python -m scripts.seed  [--name "App 1"]
"""
import argparse
import asyncio
from decimal import Decimal
import sys

from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncEngine

from app.app_names import AppNameError, check_app_name
from app.clock import Clock
from app.db import create_engine_for_url, create_session_factory
from app.key_lock import KeySecretError, lock_key, make_key
from app.models import App, Budget, BudgetMonth, Company, Key
from app.settings import SettingsError, load_settings

DEFAULT_APP_NAME = "App 1"
NORTHWIND_COMPANY = "northwind"
SEED_MONTHLY_AMOUNT = Decimal(50)
SEED_ALERT_AMOUNT = Decimal(10)


async def seed(engine: AsyncEngine, app_name: str = DEFAULT_APP_NAME) -> str:
    """Add the app, its key and its Northwind budget. Returns the readable key (never stored)."""
    plain_key = make_key()
    locked = lock_key(plain_key)  # fails early if the secret is missing

    session_factory = create_session_factory(engine)
    async with session_factory() as session, session.begin():
        await check_app_name(session, app_name)
        # The gateway may not have started yet when the seed runs.
        await session.execute(insert(Company).values(name=NORTHWIND_COMPANY).on_conflict_do_nothing())
        app = App(name=app_name)
        session.add(app)
        await session.flush()  # gives the app its id
        session.add(Key(key=locked, app_id=app.id))
        budget = Budget(
            app_id=app.id,
            company=NORTHWIND_COMPANY,
            monthly_amount=SEED_MONTHLY_AMOUNT,
            alert_amount=SEED_ALERT_AMOUNT,
        )
        session.add(budget)
        await session.flush()  # gives the budget its id
        session.add(
            BudgetMonth(
                budget_id=budget.id,
                starts_on=Clock().now().date(),
                added=SEED_MONTHLY_AMOUNT,
            )
        )
    return plain_key


async def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--name", default=DEFAULT_APP_NAME)
    args = parser.parse_args()

    try:
        settings = load_settings()
    except SettingsError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    engine = create_engine_for_url(settings.database_url)
    try:
        plain_key = await seed(engine, args.name)
    except (AppNameError, KeySecretError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    finally:
        await engine.dispose()

    print(f"Added app '{args.name}' with one working key.")
    print(f"Key: {plain_key}")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
