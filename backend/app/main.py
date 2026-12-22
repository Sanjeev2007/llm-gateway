from contextlib import asynccontextmanager
import sys
import time
import uuid

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
import uvicorn

from app.companies import fill_companies
from app.db import check_database, create_engine_for_url, create_session_factory
from app.errors import invalid_key, key_cancelled
from app.key_check import find_key, key_from_header
from app.key_lock import KeySecretError, check_secret
from app.providers import Provider, build_providers
from app.settings import Settings, SettingsError, load_settings


def format_loaded_models(settings: Settings) -> str:
    lines = [f"Loaded models (price list: {settings.price_list}):"]
    for cfg in settings.models.values():
        lines.append(f"  - {cfg.name} (company: {cfg.company}, backup: {cfg.backup_model})")
    return "\n".join(lines)


def _bad_request(detail: str) -> JSONResponse:
    return JSONResponse(
        status_code=400,
        content={"error": {"type": "bad_request", "message": f"bad request: {detail}"}},
    )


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
        # The key check comes before anything else (US-04c).
        async with app.state.session_factory() as session:
            key = await find_key(session, key_from_header(request.headers.get("authorization")))
        if key is None:
            return invalid_key().to_response()
        if key.cancelled:
            return key_cancelled().to_response()

        try:
            body = await request.json()
        except Exception:
            return _bad_request("request body must be valid JSON")

        if not isinstance(body, dict):
            return _bad_request("request body must be a JSON object")

        model = body.get("model")
        if not isinstance(model, str) or not model.strip():
            return _bad_request("model is required")
        model = model.strip()

        messages = body.get("messages")
        if not isinstance(messages, list) or len(messages) == 0:
            return _bad_request("messages must be a non-empty list")

        cleaned_messages: list[dict[str, str]] = []
        for message in messages:
            if not isinstance(message, dict):
                return _bad_request("each message must be an object with role and content")
            role = message.get("role")
            content = message.get("content")
            if not isinstance(role, str) or not role.strip():
                return _bad_request("each message must have a non-empty role")
            if not isinstance(content, str) or not content.strip():
                return _bad_request("each message must have non-empty content")
            cleaned_messages.append({"role": role.strip(), "content": content})

        model_cfg = app.state.settings.models.get(model)
        if model_cfg is None:
            return _bad_request(f"unknown model '{model}'")

        provider = app.state.providers.get(model_cfg.company)
        if provider is None:
            return JSONResponse(
                status_code=501,
                content={
                    "error": {
                        "type": "provider_not_configured",
                        "message": f"provider '{model_cfg.company}' is not implemented yet",
                    }
                },
            )

        result = await provider.chat(model=model, messages=cleaned_messages)
        return {
            "id": f"chatcmpl-{uuid.uuid4().hex[:12]}",
            "object": "chat.completion",
            "created": int(time.time()),
            "model": result.model,
            "choices": [
                {
                    "index": 0,
                    "message": {
                        "role": "assistant",
                        "content": result.reply,
                    },
                    "finish_reason": "stop",
                }
            ],
            "usage": {
                "prompt_tokens": result.tokens_in,
                "completion_tokens": result.tokens_out,
                "total_tokens": result.tokens_in + result.tokens_out,
            },
        }

    return app


def main() -> None:
    try:
        settings = load_settings()
        check_secret()  # without it no app's key can be checked
    except (SettingsError, KeySecretError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        sys.exit(1)

    app = create_app(settings)
    uvicorn.run(app, host="127.0.0.1", port=settings.port)


if __name__ == "__main__":
    main()
