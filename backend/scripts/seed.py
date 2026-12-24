"""Seed (test helper): add one app with a working key and a Northwind budget, and print the key.

Run from backend/:  uv run python -m scripts.seed  [--name "App 1"]
"""
import argparse
import asyncio
from decimal import Decimal
import sys

from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncEngine

from app.core.clock import Clock
from app.core.dashboard_errors import DashboardError
from app.core.db import create_engine_for_url, create_session_factory
from app.core.key_lock import KeySecretError, lock_key, make_key
from app.core.settings import FAKE_PROVIDER, SettingsError, load_settings
from app.models import AiProvider, GatewayKey
from app.services.app_budgets import add_budgets
from app.services.apps import save_app

DEFAULT_APP_NAME = "App 1"
SEED_MONTHLY_AMOUNT = Decimal(50)
SEED_ALERT_AMOUNT = Decimal(10)


async def seed(engine: AsyncEngine, app_name: str = DEFAULT_APP_NAME) -> str:
    """Add the app, its key and its Northwind budget. Returns the readable key (never stored)."""
    plain_key = make_key()
    locked = lock_key(plain_key)  # fails early if the secret is missing

    session_factory = create_session_factory(engine)
    now = Clock().now()
    async with session_factory() as session, session.begin():
        # The gateway may not have started yet when the seed runs.
        await session.execute(insert(AiProvider).values(name=FAKE_PROVIDER, created_at=now).on_conflict_do_nothing())
        app = await save_app(session, app_name, now)
        session.add(GatewayKey(**locked, app_id=app.id, created_at=now))
        amounts = {FAKE_PROVIDER: (SEED_MONTHLY_AMOUNT, SEED_ALERT_AMOUNT)}
        await add_budgets(session, app.id, amounts, now.date())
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
    except (DashboardError, KeySecretError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    finally:
        await engine.dispose()

    print(f"Added app '{args.name}' with one working key.")
    print(f"Key: {plain_key}")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
