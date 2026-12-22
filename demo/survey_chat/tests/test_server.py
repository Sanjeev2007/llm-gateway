"""Automated server tests for Survey chat against a stand-in gateway."""
from contextlib import asynccontextmanager
import json
import os
from pathlib import Path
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


def make_settings(**overrides: str) -> Settings:
    values = {
        "gateway_url": "http://gateway.test",
        "gateway_key": TEST_KEY,
        "model": "northwind-1",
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

    settings = make_settings(model="gpt-6-luna")
    turns = [
        {"question": "Which condition do you treat most often?", "answer": "Mostly type 2 diabetes."},
        {"question": "What first-line therapy do you choose?", "answer": "Metformin for most adults."},
    ]

    async with running_survey_app(stand_in_gateway, settings=settings) as client:
        response = await client.post("/next-question", json={"turns": turns})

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


@pytest.mark.parametrize("missing_name", ["GATEWAY_URL", "GATEWAY_KEY", "MODEL"])
def test_missing_setting_raises_clear_error_naming_it(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    missing_name: str,
):
    for name in ("GATEWAY_URL", "GATEWAY_KEY", "MODEL"):
        monkeypatch.delenv(name, raising=False)

    values = {
        "GATEWAY_URL": "http://127.0.0.1:8000",
        "GATEWAY_KEY": "gw_example_key",
        "MODEL": "northwind-1",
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
    env["MODEL"] = "northwind-1"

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
