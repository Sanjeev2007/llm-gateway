from contextlib import asynccontextmanager
import sys

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
import uvicorn

from app import dashboard_companies
from app.clock import Clock
from app.companies import fill_companies
from app.db import check_database, create_engine_for_url, create_session_factory
from app.gateway import handle_chat
from app.key_lock import KeySecretError, check_secret
from app.providers import Provider, build_providers
from app.settings import Settings, SettingsError, load_settings


def format_loaded_models(settings: Settings) -> str:
    lines = [f"Loaded models (price list: {settings.price_list}):"]
    for cfg in settings.models.values():
        lines.append(f"  - {cfg.name} (company: {cfg.company}, backup: {cfg.backup_model})")
    return "\n".join(lines)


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
        try:
            await fill_companies(engine, loaded_settings)
        except Exception as exc:
            # Database down or tables not made yet: the gateway still starts,
            # and /health reports the database as down.
            print(f"Warning: could not fill companies table: {exc}", file=sys.stderr, flush=True)
        yield
        await engine.dispose()

    app = FastAPI(title="LLM Gateway", lifespan=lifespan)
    app.state.settings = loaded_settings
    app.state.clock = Clock()
    app.state.engine = engine
    app.state.session_factory = session_factory
    app.state.providers = provider_registry

    app.add_middleware(
        CORSMiddleware,
        allow_origins=[
            "http://localhost:5173",
            "http://127.0.0.1:5173",
        ],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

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

    app.include_router(dashboard_companies.router)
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
