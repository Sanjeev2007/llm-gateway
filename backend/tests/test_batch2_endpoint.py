from pathlib import Path

import pytest

from app.core.settings import DEFAULT_SETTINGS_PATH, SettingsError, load_settings
from app.services.providers.northwind import NorthwindProvider
from tests.helpers import FakeProvider, post_chat, running_gateway, send, write_settings_file


def test_repo_settings_loads_all_three_models():
    loaded = load_settings(DEFAULT_SETTINGS_PATH)
    assert loaded.price_list in ("real", "demo")
    assert set(loaded.models.keys()) == {"gpt-6-luna", "claude-haiku-5-5", "northwind-1"}
    assert loaded.models["gpt-6-luna"].backup_model == "claude-haiku-5-5"
    assert loaded.models["claude-haiku-5-5"].backup_model == "gpt-6-luna"
    assert loaded.models["northwind-1"].backup_model == "gpt-6-luna"


def test_unknown_price_list_refuses_to_start(tmp_path: Path):
    with pytest.raises(SettingsError, match="unknown price_list 'mystery'"):
        load_settings(write_settings_file(tmp_path, price_list="mystery"))


def test_unknown_backup_model_refuses_to_start(tmp_path: Path):
    price = {"input_per_1m": "0.10", "output_per_1m": "0.40"}
    northwind = {"provider": "northwind", "backup_model": "does-not-exist", "prices": {"real": price, "demo": price}}
    with pytest.raises(SettingsError, match="does-not-exist"):
        load_settings(write_settings_file(tmp_path, models={"northwind-1": northwind}))


@pytest.mark.parametrize("backup_provider", ["openai", "northwind"])
def test_a_real_providers_backup_must_be_at_the_other_real_provider(tmp_path: Path, backup_provider):
    price = {"input_per_1m": "0.10", "output_per_1m": "0.40"}

    def model(provider, backup):
        return {"provider": provider, "backup_model": backup, "prices": {"real": price, "demo": price}}

    models = {"gpt-6-luna": model("openai", "backup-1"), "backup-1": model(backup_provider, "gpt-6-luna")}
    with pytest.raises(SettingsError, match=f"at {backup_provider}, but it must be at the other real provider"):
        load_settings(write_settings_file(tmp_path, models=models))


async def test_gateway_prints_loaded_models_on_startup(capsys):
    async with running_gateway():
        pass

    captured = capsys.readouterr()
    assert "Loaded models (price list: real):" in captured.out
    assert "northwind-1 (provider: northwind, backup: gpt-6-luna)" in captured.out
    assert "gpt-6-luna (provider: openai, backup: claude-haiku-5-5)" in captured.out


async def test_northwind_streams_in_pieces_and_returns_token_counts():
    provider = NorthwindProvider()
    chunks = [chunk async for chunk in provider.stream_chat("northwind-1", [{"role": "user", "content": "Hi"}])]
    text_chunks = [c.text for c in chunks if c.text]
    assert len(text_chunks) > 1
    assert "".join(text_chunks).startswith("Northwind AI (northwind-1) received: Hi")
    assert chunks[-1].tokens_in is not None and chunks[-1].tokens_in > 0
    assert chunks[-1].tokens_out is not None and chunks[-1].tokens_out > 0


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


@pytest.mark.parametrize(
    ("payload", "expected_fragment"),
    [
        ({"model": "", "messages": [{"role": "user", "content": "Hi"}]}, "model is required"),
        ({"model": "northwind-1", "messages": []}, "messages must be a non-empty list"),
        ({"model": "northwind-1"}, "messages must be a non-empty list"),
        ({"model": "not-a-real-model", "messages": [{"role": "user", "content": "Hi"}]}, "unknown model"),
    ],
)
async def test_bad_requests_return_400_without_calling_provider(app_key, payload, expected_fragment):
    spy = FakeProvider()
    async with running_gateway(providers={"northwind": spy}) as client:
        response = await post_chat(client, app_key, json=payload)

    assert response.status_code == 400
    assert "bad request" in response.json()["error"]["message"]
    assert expected_fragment in response.json()["error"]["message"]
    assert spy.called is False


async def test_a_list_of_text_parts_is_joined_into_one_message(app_key):
    parts = [{"type": "text", "text": "Hello"}, {"type": "text", "text": "gateway"}]
    async with running_gateway() as client:
        response = await send(client, app_key, parts)

    assert response.status_code == 200
    assert response.json()["choices"][0]["message"]["content"].endswith("received: Hello\ngateway")


@pytest.mark.parametrize(
    "content",
    [
        [],
        [{"type": "text", "text": " "}],
        [{"type": "text"}],
        ["Hello"],
        [{"type": "text", "text": "Hello"}, {"type": "image_url", "image_url": {"url": "https://example.com/a.png"}}],
    ],
)
async def test_a_message_part_that_is_not_text_is_a_bad_request(app_key, content):
    spy = FakeProvider()
    async with running_gateway(providers={"northwind": spy}) as client:
        response = await send(client, app_key, content)

    assert response.status_code == 400
    assert response.json()["error"]["message"] == "bad request: each message must have non-empty content"
    assert spy.called is False
