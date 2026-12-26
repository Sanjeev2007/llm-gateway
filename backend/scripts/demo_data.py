"""Demo data (task 101): Veridian Insights' two apps, Survey chat and Report builder, with developers, limits,
budgets and keys. Then the demo price list, so that budgets visibly fill up.

It works on the database and the settings file the gateway uses, and does what an admin does in the dashboard, so
the audit says it was your first admin. Run again, it only adds what's missing. A new key goes into Survey chat's
.env and is never printed. A key there that this database doesn't know is never written over.

Run from backend/:  uv run python -m scripts.demo_data
"""
import asyncio
from decimal import Decimal
from pathlib import Path
import re
import shutil
import sys

from dotenv import dotenv_values, set_key
from sqlalchemy import exists, make_url, select, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

from app.core.clock import Clock
from app.core.dashboard_errors import DashboardError
from app.core.db import create_engine_for_url, create_session_factory
from app.core.key_lock import KeySecretError, check_secret, fingerprint_of
from app.core.settings import DEMO_PRICE_LIST, REPO_ROOT, Settings, SettingsError, get_settings_path, load_settings
from app.models import (
    IS_APPROVED_ADMIN,
    AiProvider,
    App,
    AuditRecord,
    Budget,
    DashboardUser,
    GatewayKey,
    simple_name_sql,
)
from app.services import ai_providers, apps, developers, keys
from app.services.app_budgets import set_budgets

SURVEY_ENV = REPO_ROOT / "demo" / "survey_chat" / ".env"

BUDGET = (Decimal(50), Decimal(10))  # a month, and the alert when less than this is left
NO_BUDGET = (Decimal(0), None)  # $0 a month counts as no budget
# Each app's key name in the .env, limits (left out: the usual ones), developers and budgets.
# The developers are made up, and example.com can never get an email.
DEMO_APPS = {
    "Survey chat": {
        "key_name": "GATEWAY_KEY",
        "limits": {},
        "developers": [("Priya Nair", "priya@example.com"), ("Tom Hale", "tom@example.com")],
        "budgets": {"openai": BUDGET, "anthropic": BUDGET, "northwind": BUDGET},
    },
    # The flood script's app: fewer a minute, so that its 50 at once are refused. Money only at Northwind, so that
    # nothing it sends can cost real money at a backup.
    "Report builder": {
        "key_name": "REPORT_BUILDER_KEY",
        "limits": {"max_requests_per_minute": 20, "max_tokens_per_minute": 20_000},
        "developers": [("Maria Lopez", "maria@example.com")],
        "budgets": {"openai": NO_BUDGET, "anthropic": NO_BUDGET, "northwind": BUDGET},
    },
}


class DemoError(Exception):
    """The demo data can't be added."""


async def _app_of(session: AsyncSession, name: str) -> App | None:
    """The app with this name, also a deleted one. Capitals and signs don't count, as when an app is added."""
    same_name = text(f"{simple_name_sql('apps.name')} = {simple_name_sql('CAST(:name AS text)')}")
    return await session.scalar(select(App).where(same_name).params(name=name))


async def _has_had_key(session: AsyncSession, app_id: int) -> bool:
    """A cancelled key counts: whoever cancelled it didn't want the app to have one."""
    return await session.scalar(select(exists().where(GatewayKey.app_id == app_id)))


async def _check_keys_to_replace(session: AsyncSession, env_path: Path) -> None:
    """Refuse if a line that would get a new key holds one of another database, which would be lost."""
    saved = dotenv_values(env_path) if env_path.exists() else {}
    for name, demo in DEMO_APPS.items():
        old_key = saved.get(demo["key_name"])
        if not old_key:
            continue
        app = await _app_of(session, name)
        if app is not None and (app.is_deleted or await _has_had_key(session, app.id)):
            continue  # no new key for this one
        if not await session.scalar(select(exists().where(GatewayKey.key_fingerprint == fingerprint_of(old_key)))):
            raise DemoError(
                f"{env_path} holds a key of another database ({demo['key_name']}). Empty that line first, "
                "then run this again. Nothing was changed."
            )


async def add_demo_data(engine: AsyncEngine, settings: Settings, env_path: Path) -> tuple[list[str], list[str]]:
    """Add whatever of the two apps is missing. Gives a line about each thing added, and about each app left alone."""
    check_secret()  # before anything is saved: without it no key can be made
    session_factory = create_session_factory(engine)
    now = Clock(today=settings.test_today).now()
    async with session_factory() as session:
        admin_id = await session.scalar(
            select(DashboardUser.id).where(IS_APPROVED_ADMIN).order_by(DashboardUser.id).limit(1)
        )
    if admin_id is None:
        raise DemoError(
            "This database has no admin yet. Start the gateway and sign up in the dashboard "
            "(the first person is the admin), then run this again."
        )
    async with session_factory() as session:
        await _check_keys_to_replace(session, env_path)
    await ai_providers.fill_providers(engine, settings, now)

    added, left_alone = [], []
    for name, demo in DEMO_APPS.items():
        async with session_factory() as session:
            app = await _app_of(session, name)
        if app is None:
            try:
                app = await apps.add_app(
                    session_factory, name=name, limits=demo["limits"], developers=demo["developers"],
                    amounts=demo["budgets"], admin_id=admin_id, now=now,
                )
            except DashboardError:  # the name was another app's before a rename
                left_alone.append(f"{name}: left alone, an app with this name was renamed.")
                continue
            added.append(f"{name}: added.")
        elif app.is_deleted:
            left_alone.append(f"{name}: left alone, it was deleted.")
            continue

        async with session_factory() as session:
            has_developers = await developers.list_developers(session, app.id) or await session.scalar(
                select(exists().where(AuditRecord.app_id == app.id, AuditRecord.action == "developer_removed"))
            )
            with_budget = set(
                await session.scalars(select(AiProvider.name).join(Budget).where(Budget.app_id == app.id))
            )
            has_had_key = await _has_had_key(session, app.id)

        if not has_developers:
            for developer_name, email in demo["developers"]:
                await developers.add_developer(
                    session_factory, app_id=app.id, name=developer_name, email=email, admin_id=admin_id, now=now
                )
            added.append(f"{name}: developers added.")
        missing = {provider: amounts for provider, amounts in demo["budgets"].items() if provider not in with_budget}
        if missing:
            await set_budgets(session_factory, app.id, missing, admin_id, now)
            added.append(f"{name}: budgets added for {', '.join(missing)}.")
        if not has_had_key:
            plain_key = await keys.create_key(session_factory, app.id, admin_id, now)
            if not env_path.exists():
                shutil.copy(SURVEY_ENV.with_name(".env.example"), env_path)
            set_key(env_path, demo["key_name"], plain_key, quote_mode="never")
            added.append(f"{name}: new key saved as {demo['key_name']} in {env_path}.")
    return added, left_alone


def use_demo_prices(settings_path: Path) -> bool:
    """Change the settings file's "price_list: real" to demo, and nothing else in it. False if it has no such line."""
    changed, count = re.subn(
        r"(?m)^price_list:[ \t]*[\"']?real[\"']?(?=\s|$)",
        f"price_list: {DEMO_PRICE_LIST}",
        settings_path.read_text(encoding="utf-8"),
    )
    if count:
        settings_path.write_text(changed, encoding="utf-8")
    return bool(count)


# No default paths, so that a test can't write the real files by leaving one out.
async def set_up_demo(engine: AsyncEngine, settings: Settings, settings_path: Path, env_path: Path) -> list[str]:
    """The demo data, and the demo price list if anything was missing.

    With nothing to add, the price list is left as it is: someone may have set it back on purpose.
    """
    added, left_alone = await add_demo_data(engine, settings, env_path)
    done = added + left_alone
    if not added:
        done.append(f"Nothing was missing. The price list is still '{settings.price_list}'.")
    elif settings.price_list != DEMO_PRICE_LIST:
        if use_demo_prices(settings_path):
            done.append(f"Demo prices set in {settings_path}. Restart the gateway to use them.")
        else:
            done.append(f"Set 'price_list: {DEMO_PRICE_LIST}' in {settings_path} yourself, then restart the gateway.")
    return done


async def main() -> int:
    try:
        settings = load_settings()
    except SettingsError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    print(f"Database: {make_url(settings.database_url).render_as_string(hide_password=True)}", flush=True)

    engine = create_engine_for_url(settings.database_url)
    try:
        done = await set_up_demo(engine, settings, get_settings_path(), SURVEY_ENV)
    except (DemoError, DashboardError, KeySecretError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    except (OSError, SQLAlchemyError) as exc:
        reason = str(getattr(exc, "orig", exc)).partition("\n")[0]
        print(f"Error: {reason} Running this again adds what's still missing.", file=sys.stderr)
        return 1
    finally:
        await engine.dispose()

    print("\n".join(done))
    print("To see a key, open the app in the dashboard and show it (the look is saved in the audit).")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
