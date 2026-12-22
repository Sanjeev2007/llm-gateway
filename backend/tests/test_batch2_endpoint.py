from decimal import Decimal
import os
from pathlib import Path
import subprocess
import sys

import httpx
import pytest

from app.main import create_app
from app.providers.base import Provider, ProviderChunk
from app.providers.northwind import NorthwindProvider
from app.settings import ModelConfig, ModelPrice, Settings, SettingsError, load_settings


TEST_DATABASE_URL = "postgresql+asyncpg://sanjeev@localhost:5432/llm_gateway_test"


def _sample_settings() -> Settings:
    price = ModelPrice(input_per_1m=Decimal("0.10"), output_per_1m=Decimal("0.40"))
    demo_price = ModelPrice(input_per_1m=Decimal("50.00"), output_per_1m=Decimal("200.00"))
    return Settings(
        company_name="Veridian Insights",
        port=8000,
        database_url=TEST_DATABASE_URL,
        price_list="real",
        models={
            "northwind-1": ModelConfig(
                name="northwind-1",
                company="northwind",
                backup_model="gpt-4.1-nano",
                real_price=price,
                demo_price=demo_price,
            ),
            "gpt-4.1-nano": ModelConfig(
                name="gpt-4.1-nano",
                company="openai",
                backup_model="northwind-1",
                real_price=price,
                demo_price=demo_price,
            ),
        },
    )


def test_repo_settings_loads_all_three_models():
    loaded = load_settings()
    assert loaded.price_list in ("real", "demo")
    assert set(loaded.models.keys()) == {"gpt-4.1-nano", "claude-haiku-5-5", "northwind-1"}
    assert loaded.models["gpt-4.1-nano"].backup_model == "claude-haiku-5-5"
    assert loaded.models["claude-haiku-5-5"].backup_model == "gpt-4.1-nano"


def test_unknown_price_list_refuses_to_start(tmp_path: Path):
    bad_file = tmp_path / "settings.yaml"
    bad_file.write_text(
        "company_name: Veridian Insights\n"
        "port: 8000\n"
        f"database_url: {TEST_DATABASE_URL}\n"
        "price_list: mystery\n"
        "models:\n"
        "  northwind-1:\n"
        "    company: northwind\n"
        "    backup_model: gpt-4.1-nano\n"
        "    prices:\n"
        "      real: { input_per_1m: '0.10', output_per_1m: '0.40' }\n"
        "      demo: { input_per_1m: '50.00', output_per_1m: '200.00' }\n"
        "  gpt-4.1-nano:\n"
        "    company: openai\n"
        "    backup_model: northwind-1\n"
        "    prices:\n"
        "      real: { input_per_1m: '0.10', output_per_1m: '0.40' }\n"
        "      demo: { input_per_1m: '50.00', output_per_1m: '200.00' }\n",
        encoding="utf-8",
    )

    with pytest.raises(SettingsError, match="unknown price_list 'mystery'"):
        load_settings(bad_file)


def test_unknown_backup_model_refuses_to_start(tmp_path: Path):
    bad_file = tmp_path / "settings.yaml"
    bad_file.write_text(
        "company_name: Veridian Insights\n"
        "port: 8000\n"
        f"database_url: {TEST_DATABASE_URL}\n"
        "price_list: real\n"
        "models:\n"
        "  northwind-1:\n"
        "    company: northwind\n"
        "    backup_model: does-not-exist\n"
        "    prices:\n"
        "      real: { input_per_1m: '0.10', output_per_1m: '0.40' }\n"
        "      demo: { input_per_1m: '50.00', output_per_1m: '200.00' }\n",
        encoding="utf-8",
    )

    with pytest.raises(SettingsError, match="does-not-exist"):
        load_settings(bad_file)


async def test_gateway_prints_loaded_models_on_startup(capsys):
    app = create_app(_sample_settings())
    async with app.router.lifespan_context(app):
        pass

    captured = capsys.readouterr()
    assert "Loaded models (price list: real):" in captured.out
    assert "northwind-1 (company: northwind, backup: gpt-4.1-nano)" in captured.out
    assert "gpt-4.1-nano (company: openai, backup: northwind-1)" in captured.out


async def test_northwind_streams_in_pieces_and_returns_token_counts():
    provider = NorthwindProvider()
    chunks = [chunk async for chunk in provider.stream_chat("northwind-1", [{"role": "user", "content": "Hi"}])]
    text_chunks = [c.text for c in chunks if c.text]
    assert len(text_chunks) > 1
    assert "".join(text_chunks).startswith("Northwind AI (northwind-1) received: Hi")
    assert chunks[-1].tokens_in is not None and chunks[-1].tokens_in > 0
    assert chunks[-1].tokens_out is not None and chunks[-1].tokens_out > 0


def test_northwind_script_runs_and_prints_reply_and_tokens():
    backend_dir = Path(__file__).resolve().parents[1]
    env = os.environ.copy()
    env["PYTHONPATH"] = str(backend_dir)
    result = subprocess.run(
        [sys.executable, "scripts/test_northwind.py"],
        cwd=backend_dir,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0
    assert "Reply:" in result.stdout
    assert "Hi" in result.stdout
    assert "Tokens in:" in result.stdout
    assert "Tokens out:" in result.stdout


async def test_chat_completions_returns_openai_format_reply(app_key):
    app = create_app(_sample_settings())
    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.post(
                "/v1/chat/completions",
                headers={"Authorization": f"Bearer {app_key}"},
                json={
                    "model": "northwind-1",
                    "messages": [{"role": "user", "content": "Hello gateway"}],
                },
            )

    assert response.status_code == 200
    body = response.json()
    assert body["object"] == "chat.completion"
    assert body["model"] == "northwind-1"
    assert body["choices"][0]["message"]["role"] == "assistant"
    assert "Hello gateway" in body["choices"][0]["message"]["content"]
    assert body["usage"]["prompt_tokens"] > 0
    assert body["usage"]["completion_tokens"] > 0
    assert body["usage"]["total_tokens"] == (
        body["usage"]["prompt_tokens"] + body["usage"]["completion_tokens"]
    )


class SpyProvider(Provider):
    company = "northwind"

    def __init__(self) -> None:
        self.called = False

    async def stream_chat(self, model: str, messages: list[dict[str, str]]):
        self.called = True
        yield ProviderChunk(text="ok", tokens_in=1, tokens_out=1)


@pytest.mark.parametrize(
    ("payload", "expected_fragment"),
    [
        ({"messages": [{"role": "user", "content": "Hi"}]}, "model is required"),
        ({"model": "northwind-1", "messages": []}, "messages must be a non-empty list"),
        ({"model": "northwind-1"}, "messages must be a non-empty list"),
        ({"model": "not-a-real-model", "messages": [{"role": "user", "content": "Hi"}]}, "unknown model"),
    ],
)
async def test_bad_requests_return_400_without_calling_provider(app_key, payload, expected_fragment):
    spy = SpyProvider()
    app = create_app(_sample_settings(), providers={"northwind": spy})
    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.post(
                "/v1/chat/completions", headers={"Authorization": f"Bearer {app_key}"}, json=payload
            )

    assert response.status_code == 400
    assert "bad request" in response.json()["error"]["message"]
    assert expected_fragment in response.json()["error"]["message"]
    assert spy.called is False
