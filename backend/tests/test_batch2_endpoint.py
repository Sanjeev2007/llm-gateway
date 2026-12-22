import os
from pathlib import Path
import subprocess
import sys

import pytest

from app.providers.base import Provider, ProviderChunk
from app.providers.northwind import NorthwindProvider
from app.settings import DEFAULT_SETTINGS_PATH, SettingsError, load_settings
from tests.helpers import running_gateway, send, write_settings_file


def test_repo_settings_loads_all_three_models():
    loaded = load_settings(DEFAULT_SETTINGS_PATH)
    assert loaded.price_list in ("real", "demo")
    assert set(loaded.models.keys()) == {"gpt-4.1-nano", "claude-haiku-5-5", "northwind-1"}
    assert loaded.models["gpt-4.1-nano"].backup_model == "claude-haiku-5-5"
    assert loaded.models["claude-haiku-5-5"].backup_model == "gpt-4.1-nano"


def test_unknown_price_list_refuses_to_start(tmp_path: Path):
    with pytest.raises(SettingsError, match="unknown price_list 'mystery'"):
        load_settings(write_settings_file(tmp_path, price_list="mystery"))


def test_unknown_backup_model_refuses_to_start(tmp_path: Path):
    price = {"input_per_1m": "0.10", "output_per_1m": "0.40"}
    northwind = {"company": "northwind", "backup_model": "does-not-exist", "prices": {"real": price, "demo": price}}
    with pytest.raises(SettingsError, match="does-not-exist"):
        load_settings(write_settings_file(tmp_path, models={"northwind-1": northwind}))


async def test_gateway_prints_loaded_models_on_startup(capsys):
    async with running_gateway():
        pass

    captured = capsys.readouterr()
    assert "Loaded models (price list: real):" in captured.out
    assert "northwind-1 (company: northwind, backup: gpt-4.1-nano)" in captured.out
    assert "gpt-4.1-nano (company: openai, backup: claude-haiku-5-5)" in captured.out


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
    async with running_gateway() as client:
        response = await send(client, app_key, "Hello gateway")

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
    async with running_gateway(providers={"northwind": spy}) as client:
        response = await client.post(
            "/v1/chat/completions", headers={"Authorization": f"Bearer {app_key}"}, json=payload
        )

    assert response.status_code == 400
    assert "bad request" in response.json()["error"]["message"]
    assert expected_fragment in response.json()["error"]["message"]
    assert spy.called is False
