"""Automated server tests for Survey chat against a stand-in gateway."""
from contextlib import asynccontextmanager
import json
import os
from pathlib import Path
import re
import subprocess
import sys

import httpx
import pytest

from server import (
    GATEWAY_TIMEOUT_SECONDS,
    SYSTEM_PROMPT,
    Settings,
    SettingsError,
    create_app,
    load_settings,
)

TEST_KEY = "gw_secret_survey_chat_test_key_do_not_leak"


ONE_TURN = [{"question": "Which condition do you treat most often?", "answer": "Diabetes."}]


def make_settings(**overrides: object) -> Settings:
    values = {
        "gateway_url": "http://gateway.test",
        "gateway_key": TEST_KEY,
        "models": ("northwind-1", "gpt-6-luna", "made-up-model"),
    } | overrides
    return Settings(**values)


def gateway_reply(question: str = "What treatment do you prescribe first?") -> httpx.Response:
    return httpx.Response(
        200,
        json={
            "id": "survey-chat_20261224_101500_8f3k",
            "object": "chat.completion",
            "created": 1766571300,
            "model": "northwind-1",
            "choices": [
                {
                    "index": 0,
                    "message": {"role": "assistant", "content": question},
                    "finish_reason": "stop",
                }
            ],
            "usage": {"prompt_tokens": 64, "completion_tokens": 8, "total_tokens": 72},
        },
    )


@asynccontextmanager
async def running_survey_app(handler, settings: Settings | None = None):
    app = create_app(
        settings=settings or make_settings(),
        transport=httpx.MockTransport(handler),
    )
    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://survey.test",
        ) as client,
    ):
        client.app = app
        yield client


async def test_sends_whole_survey_with_instructions_model_and_key():
    captured: list[httpx.Request] = []

    def stand_in_gateway(request: httpx.Request) -> httpx.Response:
        captured.append(request)
        return gateway_reply("How often do patients switch treatment?")

    turns = [
        {"question": "Which condition do you treat most often?", "answer": "Mostly type 2 diabetes."},
        {"question": "What first-line therapy do you choose?", "answer": "Metformin for most adults."},
    ]

    async with running_survey_app(stand_in_gateway) as client:
        response = await client.post("/next-question", json={"turns": turns, "model": "gpt-6-luna"})

    assert response.status_code == 200
    assert len(captured) == 1
    sent = captured[0]
    assert str(sent.url) == "http://gateway.test/v1/chat/completions"
    assert sent.headers["Authorization"] == f"Bearer {TEST_KEY}"
    assert json.loads(sent.content) == {
        "model": "gpt-6-luna",
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": "Start the survey."},
            {"role": "assistant", "content": "Which condition do you treat most often?"},
            {"role": "user", "content": "Mostly type 2 diabetes."},
            {"role": "assistant", "content": "What first-line therapy do you choose?"},
            {"role": "user", "content": "Metformin for most adults."},
        ],
    }


async def test_returns_reply_as_next_question_using_shared_client():
    async with running_survey_app(lambda _req: gateway_reply("How many patients do you see weekly?")) as client:
        shared_client = client.app.state.gateway_client
        assert shared_client.timeout == httpx.Timeout(GATEWAY_TIMEOUT_SECONDS)

        first = await client.post(
            "/next-question",
            json={"turns": [{"question": "Which condition do you treat most often?", "answer": "Asthma."}]},
        )
        second = await client.post(
            "/next-question",
            json={"turns": [{"question": "Which condition do you treat most often?", "answer": "COPD."}]},
        )
        assert client.app.state.gateway_client is shared_client

    assert first.status_code == 200
    assert first.json() == {"question": "How many patients do you see weekly?"}
    assert second.status_code == 200


@pytest.mark.parametrize(
    ("status_code", "reason"),
    [
        (401, "invalid key"),
        (401, "key cancelled"),
        (401, "app deleted"),
        (402, "over budget for OpenAI"),
        (402, "no budget for OpenAI"),
        (502, "provider failed"),
        (503, "database down, try again"),
    ],
)
async def test_gateway_errors_return_plain_message_reason_and_request_id(status_code: int, reason: str):
    request_id = "survey-chat_20261224_101500_8f3k"

    def stand_in_gateway(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            status_code,
            json={"error": {"type": "gateway_error", "message": reason, "request_id": request_id}},
        )

    async with running_survey_app(stand_in_gateway) as client:
        response = await client.post(
            "/next-question",
            json={"turns": [{"question": "Which condition do you treat most often?", "answer": "Diabetes."}]},
        )

    assert response.status_code == 502
    assert response.json() == {
        "error": {
            "message": "AI is unavailable, try again",
            "reason": reason,
            "request_id": request_id,
        }
    }


@pytest.mark.parametrize(
    "failure",
    [
        httpx.ConnectError("Connection refused"),
        httpx.ReadTimeout("Gateway timed out after 75s"),
    ],
)
async def test_unreachable_or_silent_gateway_returns_plain_message_without_id(failure: httpx.HTTPError):
    def failing_gateway(request: httpx.Request) -> httpx.Response:
        raise failure

    async with running_survey_app(failing_gateway) as client:
        response = await client.post(
            "/next-question",
            json={"turns": [{"question": "Which condition do you treat most often?", "answer": "Hypertension."}]},
        )

    assert response.status_code == 503
    assert response.json() == {"error": {"message": "AI is unavailable, try again"}}


@pytest.mark.parametrize(
    "bad_body",
    [
        b"not valid json",
        json.dumps([]).encode(),
        json.dumps({"turns": []}).encode(),
        json.dumps({"turns": [{"question": "Q1?", "answer": ""}]}).encode(),
        json.dumps({"turns": [{"question": "Q1?", "answer": "   "}]}).encode(),
        json.dumps({"turns": [{"question": "Q1?", "answer": "a" * 2001}]}).encode(),
        json.dumps({"turns": [{"question": f"Q{i}?", "answer": f"A{i}"} for i in range(5)]}).encode(),
    ],
)
async def test_refuses_empty_too_long_too_many_or_malformed_answers_without_calling_gateway(bad_body: bytes):
    called = False

    def stand_in_gateway(_request: httpx.Request) -> httpx.Response:
        nonlocal called
        called = True
        return gateway_reply()

    async with running_survey_app(stand_in_gateway) as client:
        response = await client.post(
            "/next-question",
            content=bad_body,
            headers={"Content-Type": "application/json"},
        )

    assert response.status_code == 400
    assert called is False


async def test_allows_four_answers_at_2000_character_limit():
    turns = [{"question": f"Q{i}?", "answer": "a" * 2000} for i in range(4)]

    async with running_survey_app(lambda _req: gateway_reply("Question 5?")) as client:
        response = await client.post("/next-question", json={"turns": turns})

    assert response.status_code == 200
    assert response.json() == {"question": "Question 5?"}


async def test_gateway_key_never_appears_in_page_or_responses():
    def leaky_gateway(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            401,
            json={
                "error": {
                    "type": "invalid_key",
                    "message": f"invalid key {TEST_KEY}",
                    "request_id": f"req_{TEST_KEY}",
                }
            },
        )

    async with running_survey_app(leaky_gateway) as client:
        page = await client.get("/")
        error_reply = await client.post(
            "/next-question",
            json={"turns": [{"question": "Which condition do you treat most often?", "answer": "Migraine."}]},
        )

    assert page.status_code == 200
    assert "Veridian Insights" in page.text
    assert "Doctor survey" in page.text
    assert "Which condition do you treat most often?" in page.text
    assert TEST_KEY not in page.text
    assert "gw_" not in page.text

    assert error_reply.status_code == 502
    assert TEST_KEY not in error_reply.text


@pytest.mark.parametrize("body", [{}, {"model": ""}])
async def test_the_gateways_default_sends_no_model(body: dict):
    sent: list[dict] = []

    def stand_in_gateway(request: httpx.Request) -> httpx.Response:
        sent.append(json.loads(request.content))
        return gateway_reply()

    async with running_survey_app(stand_in_gateway) as client:
        response = await client.post("/next-question", json={"turns": ONE_TURN} | body)

    assert response.status_code == 200
    assert list(sent[0]) == ["messages"]


@pytest.mark.parametrize("model", ["gpt-6.3-astra", None, 1, ["northwind-1"]])
async def test_a_model_that_is_not_listed_is_not_sent_to_the_gateway(model: object):
    def stand_in_gateway(_request: httpx.Request) -> httpx.Response:
        raise AssertionError("the gateway was called")

    async with running_survey_app(stand_in_gateway) as client:
        response = await client.post("/next-question", json={"turns": ONE_TURN, "model": model})

    assert response.status_code == 400


async def test_the_gateways_refusal_of_a_model_is_the_message():
    refusal = "bad request: unknown model 'made-up-model'"
    error = {"type": "bad_request", "message": refusal, "request_id": "survey-chat_20261224_101500_8f3k"}

    async with running_survey_app(lambda _req: httpx.Response(400, json={"error": error})) as client:
        response = await client.post("/next-question", json={"turns": ONE_TURN, "model": "made-up-model"})

    assert response.json() == {
        "error": {"message": f"The gateway refused this: {refusal}", "request_id": error["request_id"]}
    }


async def test_the_page_lists_the_gateways_default_first_then_the_models_with_their_providers():
    settings = make_settings(models=("northwind-1", "gpt-6-luna", "claude-haiku-5-5", '<made-up "model">'))

    async with running_survey_app(lambda _req: gateway_reply(), settings=settings) as client:
        page = (await client.get("/")).text

    options = re.findall(r'<button type="button" class="model-option" data-model="([^"]*)"[^>]*>(.*?)</button>', page)
    assert [model for model, _ in options] == [
        "", "northwind-1", "gpt-6-luna", "claude-haiku-5-5", "&lt;made-up &quot;model&quot;&gt;",
    ]
    shown = [re.sub("<[^>]*>", " ", inside).split() for _, inside in options]
    assert shown[:4] == [
        ["Gateway&#x27;s", "default"], ["N", "northwind-1", "Fake"], ["O", "gpt-6-luna"], ["A", "claude-haiku-5-5"],
    ]
    assert '<made-up "model">' not in page


@pytest.mark.parametrize(
    ("lines", "models", "picked"),
    [
        ("MODELS= northwind-1, gpt-6-luna,,made-up-model ", ("northwind-1", "gpt-6-luna", "made-up-model"), ""),
        ("MODEL=claude-haiku-5-5", ("claude-haiku-5-5",), "claude-haiku-5-5"),  # a .env from before the list
        ("MODEL=claude-haiku-5-5\nMODELS=gpt-6-luna", ("gpt-6-luna",), ""),
        ("", (), ""),
    ],
)
async def test_the_page_lists_the_models_of_the_settings_and_starts_on_the_gateways_default(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, lines: str, models: tuple[str, ...], picked: str
):
    for name in ("GATEWAY_URL", "GATEWAY_KEY", "MODEL", "MODELS"):
        monkeypatch.delenv(name, raising=False)
    env_file = tmp_path / ".env"
    env_file.write_text(f"GATEWAY_URL=http://127.0.0.1:8000\nGATEWAY_KEY=gw_example_key\n{lines}", encoding="utf-8")
    settings = load_settings(env_file)

    async with running_survey_app(lambda _req: gateway_reply(), settings=settings) as client:
        page = (await client.get("/")).text

    assert settings.models == models
    options = re.findall(r'data-model="([^"]*)" aria-pressed="(\w+)"', page)
    assert [model for model, _ in options] == ["", *models]
    # "Gateway's default" is picked, except with only the old MODEL: an empty name is it.
    assert [model for model, pressed in options if pressed == "true"] == [picked]


@pytest.mark.parametrize("missing_name", ["GATEWAY_URL", "GATEWAY_KEY"])
def test_missing_setting_raises_clear_error_naming_it(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    missing_name: str,
):
    for name in ("GATEWAY_URL", "GATEWAY_KEY"):
        monkeypatch.delenv(name, raising=False)

    values = {
        "GATEWAY_URL": "http://127.0.0.1:8000",
        "GATEWAY_KEY": "gw_example_key",
    }
    values[missing_name] = "   "
    env_file = tmp_path / ".env"
    env_file.write_text("\n".join(f"{k}={v}" for k, v in values.items()), encoding="utf-8")

    with pytest.raises(SettingsError, match=missing_name):
        load_settings(env_file)


def test_starting_server_without_gateway_key_exits_cleanly():
    survey_dir = Path(__file__).resolve().parents[1]
    env = os.environ.copy()
    env["GATEWAY_URL"] = "http://127.0.0.1:8000"
    env["GATEWAY_KEY"] = ""

    result = subprocess.run(
        [sys.executable, "server.py"],
        cwd=survey_dir,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 1
    assert "GATEWAY_KEY" in result.stderr
    assert "Traceback" not in result.stderr
