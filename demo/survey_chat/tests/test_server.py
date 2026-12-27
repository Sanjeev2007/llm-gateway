"""Automated server tests for Survey chat against a stand-in gateway."""
import asyncio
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


REQUEST_ID = "survey-chat_20261224_101500_8f3k"


def piece(**delta: str) -> dict:
    return {
        "id": REQUEST_ID,
        "object": "chat.completion.chunk",
        "created": 1766571300,
        "model": "northwind-1",
        "choices": [{"index": 0, "delta": delta, "finish_reason": None}],
    }


def gateway_stream(*events: dict | str) -> httpx.Response:
    lines = [event if isinstance(event, str) else json.dumps(event) for event in events]
    return httpx.Response(200, text="".join(f"data: {line}\n\n" for line in lines))


def gateway_reply(question: str = "What treatment do you prescribe first?") -> httpx.Response:
    return gateway_stream(piece(role="assistant", content=""), piece(content=question), piece(), "[DONE]")


def lines_of(response: httpx.Response) -> list[dict]:
    return [json.loads(line) for line in response.text.splitlines()]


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
        "stream": True,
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
    assert lines_of(first) == [{"words": "How many patients do you see weekly?"}, {"done": True}]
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


ONE_TURN = [{"question": "Which condition do you treat most often?", "answer": "Diabetes."}]


async def test_each_piece_of_the_reply_is_a_line_for_the_page():
    pieces = [piece(role="assistant", content=""), piece(content="How "), piece(content="often?"), piece()]
    async with running_survey_app(lambda _req: gateway_stream(*pieces, "[DONE]")) as client:
        response = await client.post("/next-question", json={"turns": ONE_TURN})

    assert lines_of(response) == [{"words": "How "}, {"words": "often?"}, {"done": True}]


async def test_a_reply_that_breaks_off_ends_with_the_reason_and_the_request_id():
    error = {"error": {"type": "provider_failed", "message": f"provider failed {TEST_KEY}", "request_id": REQUEST_ID}}
    async with running_survey_app(lambda _req: gateway_stream(piece(content="How "), error)) as client:
        response = await client.post("/next-question", json={"turns": ONE_TURN})

    broke_off = {
        "message": "The question broke off, try again",
        "reason": "provider failed [redacted]",
        "request_id": REQUEST_ID,
    }
    assert lines_of(response) == [{"words": "How "}, {"error": broke_off}]


class _BreaksOff(httpx.AsyncByteStream):
    async def __aiter__(self):
        yield f"data: {json.dumps(piece(content='How '))}\n\n".encode()
        raise httpx.ReadTimeout("nothing new for 75 seconds")


@pytest.mark.parametrize(
    ("answer", "words", "message"),
    [
        (httpx.Response(200, stream=_BreaksOff()), ["How "], "The question broke off, try again"),
        (gateway_stream(piece(content="How ")), ["How "], "The question broke off, try again"),  # no [DONE]
        (gateway_stream(piece(role="assistant", content=""), piece(), "[DONE]"), [], "AI is unavailable, try again"),
        (gateway_stream(piece(content=" "), piece(), "[DONE]"), [" "], "AI is unavailable, try again"),
        (httpx.Response(200, text="<html>not the gateway</html>"), [], "AI is unavailable, try again"),
    ],
)
async def test_a_reply_without_a_proper_end_is_never_shown_as_a_question(answer, words, message):
    async with running_survey_app(lambda _req: answer) as client:
        response = await client.post("/next-question", json={"turns": ONE_TURN})

    *told, last = lines_of(response)
    assert told == [{"words": each} for each in words]
    assert last == {"error": {"message": message, "reason": None, "request_id": None}}


class _WritesForever(httpx.AsyncByteStream):
    is_closed = False

    async def __aiter__(self):
        yield f"data: {json.dumps(piece(content='How '))}\n\n".encode()
        await asyncio.Event().wait()

    async def aclose(self) -> None:
        self.is_closed = True


async def test_closing_the_page_halfway_closes_the_connection_to_the_gateway():
    reply = _WritesForever()
    app = create_app(
        settings=make_settings(),
        transport=httpx.MockTransport(lambda _req: httpx.Response(200, stream=reply)),
    )
    has_words = asyncio.Event()
    asked = False

    async def receive() -> dict:
        nonlocal asked
        if not asked:
            asked = True
            return {"type": "http.request", "body": json.dumps({"turns": ONE_TURN}).encode(), "more_body": False}
        await has_words.wait()
        return {"type": "http.disconnect"}

    async def send(message: dict) -> None:
        if b"How " in message.get("body", b""):
            has_words.set()

    scope = {
        "type": "http",
        "asgi": {"version": "3.0", "spec_version": "2.3"},  # as uvicorn says
        "http_version": "1.1",
        "method": "POST",
        "path": "/next-question",
        "raw_path": b"/next-question",
        "query_string": b"",
        "headers": [],
    }
    async with app.router.lifespan_context(app):
        await asyncio.wait_for(app(scope, receive, send), timeout=5)

    assert reply.is_closed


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
    assert lines_of(response) == [{"words": "Question 5?"}, {"done": True}]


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
