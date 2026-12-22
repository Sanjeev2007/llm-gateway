"""Shared by the tests: settings, a running gateway and one way to send a request."""
from contextlib import asynccontextmanager
from dataclasses import replace
from decimal import Decimal
from pathlib import Path

import httpx
import yaml

from app.main import create_app
from app.settings import DEFAULT_SETTINGS_PATH, ModelConfig, ModelPrice, Settings
from tests.conftest import TEST_DATABASE_URL

NORTHWIND_PRICE = ModelPrice(input_per_1m=Decimal("0.10"), output_per_1m=Decimal("0.40"))
DEMO_PRICE = ModelPrice(input_per_1m=Decimal("50"), output_per_1m=Decimal("200"))


def make_settings(**changes) -> Settings:
    def model(name, company, backup):
        return ModelConfig(name=name, company=company, backup_model=backup, real_price=NORTHWIND_PRICE, demo_price=DEMO_PRICE)

    settings = Settings(
        company_name="Veridian Insights",
        port=8000,
        database_url=TEST_DATABASE_URL,
        models={
            "gpt-4.1-nano": model("gpt-4.1-nano", "openai", "claude-haiku-5-5"),
            "claude-haiku-5-5": model("claude-haiku-5-5", "anthropic", "gpt-4.1-nano"),
            "northwind-1": model("northwind-1", "northwind", "gpt-4.1-nano"),
        },
    )
    return replace(settings, **changes)


def write_settings_file(folder: Path, **changes) -> Path:
    """A copy of the project's settings.yaml with some fields changed."""
    fields = yaml.safe_load(DEFAULT_SETTINGS_PATH.read_text(encoding="utf-8")) | changes
    path = folder / "settings.yaml"
    path.write_text(yaml.safe_dump(fields), encoding="utf-8")
    return path


@asynccontextmanager
async def running_gateway(settings: Settings | None = None, providers=None):
    """Start a gateway on the test database and give a client for it. `client.app` is the app."""
    app = create_app(settings or make_settings(), providers=providers)
    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            client.app = app
            yield client


async def send(client, key, content="Hi", model="northwind-1", **extra):
    headers = {"Authorization": f"Bearer {key}"} if key else {}
    body = {"model": model, "messages": [{"role": "user", "content": content}], **extra}
    return await client.post("/v1/chat/completions", headers=headers, json=body)
