"""Demo data (task 101): Veridian Insights' two apps, Survey chat and Report builder, with developers, limits,
budgets and keys. Then the demo price list, so that budgets visibly fill up.

It works on the database and the settings file the gateway uses, and does what an admin does in the dashboard, so
the audit says it was your first admin. Run again, it only adds what's missing. A new key goes into Survey chat's
.env and is never printed. A key there that this database doesn't know is never written over.

Run from backend/:  uv run python -m scripts.demo_data
"""
import asyncio
from datetime import datetime
from decimal import Decimal
from pathlib import Path
import re
import shutil
import sys

from dotenv import dotenv_values, set_key
from sqlalchemy import exists, make_url, select, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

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
from app.services.app_lookup import lock_app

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
    # The flood script's app: as few a minute as can run at once, so that once the first 5 of its 50 are let through, all
    # others are refused. With more, one that finds a free place can be the newest, and the Live map doesn't call the app
    # blocked. Money only at Northwind, so that nothing it sends can cost real money at a backup.
    "Report builder": {
        "key_name": "REPORT_BUILDER_KEY",
        "limits": {"max_requests_per_minute": 5, "max_tokens_per_minute": 20_000},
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


async def _make_key(
    session_factory: async_sessionmaker[AsyncSession],
    app_id: int,
    admin_id: int,
    now: datetime,
    env_path: Path,
    key_name: str,
    port: int,
) -> None:
    """Make the app's key and write it into .env before it's saved, so that a failed write takes the key back."""
    async with session_factory() as session, session.begin():
        await lock_app(session, app_id)
        plain_key = await keys.add_key(session, app_id, admin_id, now)
        if not env_path.exists():
            shutil.copy(SURVEY_ENV.with_name(".env.example"), env_path)
            set_key(env_path, "GATEWAY_URL", f"http://127.0.0.1:{port}", quote_mode="never")
        set_key(env_path, key_name, plain_key, quote_mode="never")


async def add_demo_data(
    engine: AsyncEngine, settings: Settings, env_path: Path, added: list[str], notes: list[str]
) -> None:
    """Add whatever of the two apps is missing.

    `added` gets a line about each thing as soon as it's saved, so that it's known even if a later step fails.
    `notes` gets what was left alone, and what's left to do by hand.
    """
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

    for name, demo in DEMO_APPS.items():
        async with session_factory() as session:
            app = await _app_of(session, name)
        if app is None:
            try:
                app = await apps.add_app(
                    session_factory, name=name, limits=demo["limits"], developers=demo["developers"],
                    amounts=demo["budgets"], default_model=settings.default_model, admin_id=admin_id, now=now,
                )
            except DashboardError:  # the name was another app's before a rename
                notes.append(f"{name}: left alone, an app with this name was renamed.")
                continue
            added.append(f"{name}: added.")
        elif app.is_deleted:
            notes.append(f"{name}: left alone, it was deleted.")
            continue

        async with session_factory() as session, session.begin():
            await lock_app(session, app.id)
            had_developers = await developers.list_developers(session, app.id) or await session.scalar(
                select(exists().where(AuditRecord.app_id == app.id, AuditRecord.action == "developer_removed"))
            )
            if not had_developers:
                await developers.add_developers(session, app.id, demo["developers"], admin_id, now)
        if not had_developers:
            added.append(f"{name}: developers added.")

        async with session_factory() as session:
            with_budget = set(
                await session.scalars(select(AiProvider.name).join(Budget).where(Budget.app_id == app.id))
            )
            has_had_key = await _has_had_key(session, app.id)
            has_working_key = await session.scalar(
                select(exists().where(GatewayKey.app_id == app.id, GatewayKey.is_cancelled.is_(False)))
            )
        missing = {provider: amounts for provider, amounts in demo["budgets"].items() if provider not in with_budget}
        if missing:
            await set_budgets(session_factory, app.id, missing, admin_id, now)
            added.append(f"{name}: budgets added for {', '.join(missing)}.")
        key_name = demo["key_name"]
        if not has_had_key:
            await _make_key(session_factory, app.id, admin_id, now, env_path, key_name, settings.port)
            added.append(f"{name}: new key saved as {key_name} in {env_path}.")
        elif has_working_key and not (env_path.exists() and dotenv_values(env_path).get(key_name)):
            notes.append(f"{name}: show the key in the dashboard and paste it as {key_name} in {env_path}.")


def use_demo_prices(settings_path: Path) -> bool:
    """Change the settings file's "price_list: real" to demo, and nothing else in it.

    False if it has no such line, or the file can't be written.
    """
    try:
        changed, count = re.subn(
            r"(?m)^price_list:[ \t]*[\"']?real[\"']?(?=\s|$)",
            f"price_list: {DEMO_PRICE_LIST}",
            settings_path.read_text(encoding="utf-8"),
        )
        if count:
            settings_path.write_text(changed, encoding="utf-8")
    except OSError:
        return False
    return bool(count)


# No default paths, so that a test can't write the real files by leaving one out.
async def set_up_demo(
    engine: AsyncEngine, settings: Settings, settings_path: Path, env_path: Path, report: list[str]
) -> None:
    """The demo data, and the demo price list if anything was added, also when a later step failed.

    With nothing added, the price list is left as it is: someone may have set it back on purpose.
    `report` gets the lines to print, also when this raises.
    """
    added, notes = [], []
    try:
        await add_demo_data(engine, settings, env_path, added, notes)
    finally:
        report += added + notes
        if added and settings.price_list != DEMO_PRICE_LIST:
            if use_demo_prices(settings_path):
                report.append(
                    f"Demo prices set in {settings_path}. Restart the gateway to use them. "
                    "settings.yaml is tracked by git, so it now shows as changed."
                )
            else:
                report.append(f"Set 'price_list: {DEMO_PRICE_LIST}' in {settings_path} by hand, then restart the gateway.")
    if not added:
        report.append(f"Nothing was added. The price list is still '{settings.price_list}'.")


async def main() -> int:
    try:
        settings = load_settings()
    except SettingsError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    print(f"Database: {make_url(settings.database_url).render_as_string(hide_password=True)}", flush=True)

    engine = create_engine_for_url(settings.database_url)
    report, error = [], None
    try:
        await set_up_demo(engine, settings, get_settings_path(), SURVEY_ENV, report)
    except (DemoError, DashboardError, KeySecretError) as exc:
        error = str(exc)
    except (OSError, SQLAlchemyError) as exc:
        reason = str(getattr(exc, "orig", exc)).partition("\n")[0]
        error = f"{reason} Running this again adds what's still missing."
    finally:
        await engine.dispose()

    for line in report:
        print(line)
    if error:
        print(f"Error: {error}", file=sys.stderr)
        return 1
    print("To see a key, open the app in the dashboard and show it (the look is saved in the audit).")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
