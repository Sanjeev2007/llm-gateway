import asyncio
from collections.abc import Awaitable, Callable
from contextlib import asynccontextmanager
import sys

from fastapi import APIRouter, Depends, FastAPI, Request
import uvicorn

from app import (
    companies,
    crash_recovery,
    dashboard_app_list,
    dashboard_app_page,
    dashboard_apps,
    dashboard_audit,
    dashboard_budgets,
    dashboard_companies,
    dashboard_errors,
    dashboard_keys,
    dashboard_live_map,
    dashboard_login,
    dashboard_people,
    dashboard_requests,
    dashboard_usage,
)
from app.clock import Clock
from app.db import check_database, create_engine_for_url, create_session_factory
from app.gateway import handle_chat
from app.key_lock import KeySecretError, check_secret
from app.providers import build_providers
from app.providers.base import Provider
from app.role_check import check_role
from app.settings import Settings, SettingsError, load_settings
from app.top_ups import bring_all_budgets_up_to_date


def format_loaded_models(settings: Settings) -> str:
    lines = [f"Loaded models (price list: {settings.price_list}):"]
    for cfg in settings.models.values():
        lines.append(f"  - {cfg.name} (company: {cfg.company}, backup: {cfg.backup_model})")
    return "\n".join(lines)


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


def create_app(
    settings: Settings | None = None,
    providers: dict[str, Provider] | None = None,
) -> FastAPI:
    loaded_settings = settings if settings is not None else load_settings()
    engine = create_engine_for_url(loaded_settings.database_url)
    session_factory = create_session_factory(engine)
    provider_registry = providers if providers is not None else build_providers()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        print(format_loaded_models(loaded_settings), flush=True)
        startup_time = app.state.clock.now()
        startup_steps: list[tuple[str, Callable[[], Awaitable[object]], Callable[[], float]]] = [
            (
                "companies table filled",
                lambda: companies.fill_companies(engine, loaded_settings),
                lambda: companies.RETRY_SECONDS,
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
                lambda: bring_all_budgets_up_to_date(session_factory, app.state.clock.today()),
                lambda: companies.RETRY_SECONDS,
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
        for provider in app.state.providers.values():
            await provider.close()
        await engine.dispose()

    app = FastAPI(title="LLM Gateway", lifespan=lifespan)
    app.state.settings = loaded_settings
    app.state.clock = Clock(today=loaded_settings.test_today)
    app.state.engine = engine
    app.state.session_factory = session_factory
    app.state.providers = provider_registry

    @app.get("/health")
    async def health() -> dict[str, str]:
        db_ok = await check_database(app.state.engine)
        return {
            "status": "ok",
            "company_name": app.state.settings.company_name,
            "database": "ok" if db_ok else "down",
        }

    @app.post("/v1/chat/completions")
    async def chat_completions(request: Request):
        return await handle_chat(app, await request.body(), request.headers.get("authorization"))

    dashboard_errors.add_error_answers(app)
    app.include_router(dashboard_login.router)
    # All other dashboard addresses go in here, so that none can forget the role check.
    dashboard = APIRouter(prefix="/api", dependencies=[Depends(check_role)])
    dashboard.include_router(dashboard_companies.router)
    dashboard.include_router(dashboard_people.router)
    dashboard.include_router(dashboard_audit.router)
    dashboard.include_router(dashboard_apps.router)
    dashboard.include_router(dashboard_keys.router)
    dashboard.include_router(dashboard_budgets.router)
    dashboard.include_router(dashboard_app_list.router)
    dashboard.include_router(dashboard_app_page.router)
    dashboard.include_router(dashboard_requests.router)
    dashboard.include_router(dashboard_live_map.router)
    dashboard.include_router(dashboard_usage.router)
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
    # A request waiting on a silent company would otherwise hold up Ctrl+C for ever.
    uvicorn.run(app, host="127.0.0.1", port=settings.port, timeout_graceful_shutdown=5)


if __name__ == "__main__":
    main()
