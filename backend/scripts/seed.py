"""Seed (test helper): add one app with one working key and print the key.

Run from backend/:  uv run python -m scripts.seed  [--name "App 1"]
"""
import argparse
import asyncio
import sys

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncEngine

from app.db import create_engine_for_url, create_session_factory
from app.key_lock import KeySecretError, lock_key, make_key
from app.models import App, Key
from app.settings import SettingsError, load_settings

DEFAULT_APP_NAME = "App 1"


class SeedError(Exception):
    pass


async def seed(engine: AsyncEngine, app_name: str = DEFAULT_APP_NAME) -> str:
    """Add the app and its key. Returns the readable key (never stored)."""
    plain_key = make_key()
    locked = lock_key(plain_key)  # fails early if the secret is missing

    session_factory = create_session_factory(engine)
    async with session_factory() as session, session.begin():
        taken = await session.scalar(select(App.id).where(App.name == app_name))
        if taken is not None:
            raise SeedError(f"App '{app_name}' already exists, so the seed was not run again.")
        app = App(name=app_name)
        session.add(app)
        await session.flush()  # gives the app its id
        session.add(Key(key=locked, app_id=app.id))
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
    except (SeedError, KeySecretError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    finally:
        await engine.dispose()

    print(f"Added app '{args.name}' with one working key.")
    print(f"Key: {plain_key}")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
