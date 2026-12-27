import asyncio
from collections.abc import Awaitable, Callable
from contextlib import asynccontextmanager
import logging
import sys

from fastapi import APIRouter, Depends, FastAPI, Request
import uvicorn

from app.core import dashboard_errors
from app.core.clock import Clock
from app.core.db import GATEWAY_POOL, STATEMENT_SECONDS, check_database, create_engine_for_url, create_session_factory
from app.core.key_lock import KeySecretError, check_secret
from app.core.settings import Settings, SettingsError, load_settings
from app.core.tries_count import TriesCount
from app.routers import (
    alerts,
    app_list,
    app_page,
    apps,
    audit,
    budgets,
    keys,
    live_map,
    login,
    people,
    requests,
    usage,
)
from app.routers import providers as providers_router
from app.services import ai_providers, crash_recovery
from app.services.alert_emails import AlertEmails
from app.services.emails import Emails
from app.services.gateway import handle_chat, tell_default_model
from app.services.key_check import KeyLookup
from app.services.providers import build_providers
from app.services.providers.base import Provider
from app.services.role_check import check_role
from app.services.streaming import finish_replies
from app.services.top_ups import bring_due_budgets_up_to_date


def format_loaded_models(settings: Settings) -> str:
    lines = [f"Loaded models (price list: {settings.price_list}):"]
    for cfg in settings.models.values():
        lines.append(f"  - {cfg.name} (provider: {cfg.provider}, backup: {cfg.backup_model})")
    return "\n".join(lines)


def _without_query(record: logging.LogRecord) -> bool:
    """Cut an access line's address at its "?". What someone searched for is behind it, which may be private."""
    client, method, address, version, status = record.args
    record.args = (client, method, address.split("?")[0], version, status)
    return True


# On uvicorn's own logger, and as this file is loaded: so it counts however the gateway is started.
logging.getLogger("uvicorn.access").addFilter(_without_query)


async def _retry_startup_steps(
    pending: list[tuple[str, Callable[[], Awaitable[object]], Callable[[], float]]],
) -> None:
    """Retry any startup database steps in order until the database is back."""
    remaining = list(pending)
    while remaining:
        await asyncio.sleep(min(get_delay() for _, _, get_delay in remaining))
        still_pending = []
        for label, step, get_delay in remaining:
            try:
                await step()
            except Exception:  # noqa: BLE001 - database still down, startup already warned
                still_pending.append((label, step, get_delay))
            else:
                print(f"The database is back: {label}.", flush=True)
        remaining = still_pending


def _keep_in_memory(app: FastAPI) -> None:
    """What isn't saved, and so only works with one gateway process."""
    app.state.running_streams = set()
    # Against floods and guessing.
    app.state.key_lookup = KeyLookup(app.state.session_factory)
    app.state.wrong_passwords = TriesCount(5, 15 * 60, wait_from_last=True)  # for a username, and from an address
    app.state.sign_up_checks = TriesCount(30, 60)  # from an address
    app.state.password_emails = TriesCount(3, 15 * 60)  # for an email, and from an address
    app.state.new_passwords = TriesCount(30, 60)  # by link, from an address


def _start_emails(app: FastAPI) -> None:
    app.state.emails.say_if_to_log_only()
    app.state.alert_emails = AlertEmails(app.state)
    app.state.alert_emails.start()


async def _close(app: FastAPI) -> None:
    await finish_replies(app.state.running_streams)
    # Among the other emails, so that all of them together get one moment to finish.
    app.state.emails.in_background(app.state.alert_emails.finish())
    await app.state.emails.finish()  # first: one may still need the database
    for provider in app.state.providers.values():
        await provider.close()
    await app.state.engine.dispose()


def _add_addresses_for_apps(app: FastAPI) -> None:
    """What the apps call, each with its key."""

    @app.post("/v1/chat/completions")
    async def chat_completions(request: Request):
        return await handle_chat(
            app, await request.body(), request.headers.get("authorization"), request.client.host
        )

    @app.get("/v1/default-model")
    async def default_model(request: Request):
        return await tell_default_model(app, request.headers.get("authorization"), request.client.host)


def create_app(
    settings: Settings | None = None,
    providers: dict[str, Provider] | None = None,
) -> FastAPI:
    loaded_settings = settings if settings is not None else load_settings()
    engine = create_engine_for_url(loaded_settings.database_url, STATEMENT_SECONDS, **GATEWAY_POOL)
    session_factory = create_session_factory(engine)
    provider_registry = providers if providers is not None else build_providers()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        print(format_loaded_models(loaded_settings), flush=True)
        _start_emails(app)
        startup_time = app.state.clock.now()
        startup_steps: list[tuple[str, Callable[[], Awaitable[object]], Callable[[], float]]] = [
            (
                "providers table filled",
                lambda: ai_providers.fill_providers(engine, loaded_settings, app.state.clock.now()),
                lambda: ai_providers.RETRY_SECONDS,
            ),
            (
                "crash recovery complete",
                lambda: crash_recovery.recover_crashed_requests(
                    session_factory, recovered_at=app.state.clock.now(), started_before=startup_time
                ),
                lambda: crash_recovery.RETRY_SECONDS,
            ),
            (
                "budgets brought up to date",
                lambda: bring_due_budgets_up_to_date(session_factory, app.state.clock.today()),
                lambda: ai_providers.RETRY_SECONDS,
            ),
        ]

        pending = []
        for index, (label, step, get_delay) in enumerate(startup_steps):
            try:
                if index == 1:
                    # Immediate startup recovery runs before any request can arrive, so no cutoff is needed.
                    await crash_recovery.recover_crashed_requests(session_factory, recovered_at=startup_time)
                else:
                    await step()
            except Exception as exc:  # noqa: BLE001 - keep starting when database is down
                print(f"Warning: could not run '{label}' yet: {exc}", file=sys.stderr, flush=True)
                pending.append((label, step, get_delay))

        retry_task = asyncio.create_task(_retry_startup_steps(pending)) if pending else None
        yield
        if retry_task is not None:
            retry_task.cancel()
            await asyncio.gather(retry_task, return_exceptions=True)
        await _close(app)

    app = FastAPI(title="LLM Gateway", lifespan=lifespan)
    app.state.settings = loaded_settings
    app.state.clock = Clock(today=loaded_settings.test_today)
    app.state.engine = engine
    app.state.session_factory = session_factory
    app.state.providers = provider_registry
    app.state.emails = Emails()
    _keep_in_memory(app)

    @app.get("/health")
    async def health() -> dict[str, str]:
        db_ok = await check_database(app.state.engine)
        return {
            "status": "ok",
            "company_name": app.state.settings.company_name,
            "database": "ok" if db_ok else "down",
        }

    _add_addresses_for_apps(app)
    dashboard_errors.add_error_answers(app)
    app.include_router(login.router)
    # These have their own role check, which doesn't count as using the dashboard.
    app.include_router(people.menu_router)
    app.include_router(alerts.router)
    app.include_router(live_map.news_router)
    # All other dashboard addresses go in here, so that none can forget the role check.
    dashboard = APIRouter(prefix="/api", dependencies=[Depends(check_role)])
    for pages in (
        providers_router, people, audit, apps, keys, budgets, app_list, app_page, requests, live_map, usage,
    ):
        dashboard.include_router(pages.router)
    app.include_router(dashboard)
    return app


def main() -> None:
    try:
        settings = load_settings()
        check_secret()  # without it no app's key can be checked
    except (SettingsError, KeySecretError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        sys.exit(1)

    app = create_app(settings)
    uvicorn.run(
        app,
        host="127.0.0.1",
        port=settings.port,
        # A request waiting on a silent provider would otherwise hold up Ctrl+C for ever.
        timeout_graceful_shutdown=5,
        # Or a client could choose its own address with X-Forwarded-For, a new one for each guess.
        proxy_headers=False,
    )


if __name__ == "__main__":
    main()
