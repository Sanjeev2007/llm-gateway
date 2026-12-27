"""Automated server tests for Survey chat against a stand-in gateway."""
import asyncio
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
    DEFAULT_MODEL_TIMEOUT_SECONDS,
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


async def test_each_piece_of_the_reply_is_a_line_for_the_page():
    pieces = [piece(role="assistant", content=""), piece(content="How "), piece(content="often?"), piece()]
    async with running_survey_app(lambda _req: gateway_stream(*pieces, "[DONE]")) as client:
        response = await client.post("/next-question", json={"turns": ONE_TURN})

    assert lines_of(response) == [{"words": "How "}, {"words": "often?"}, {"done": True}]


@pytest.mark.parametrize(
    ("model", "backup"),
    [
        ("gpt-6-luna", "OpenAI"),
        ("claude-haiku-5-5", "Anthropic"),
        ("northwind-2", "Northwind AI"),
        ("new-1", "new-1"),
    ],
)
async def test_the_page_is_told_which_backup_answered_once_the_question_is_complete(model: str, backup: str):
    reply = gateway_stream(piece(content="How often?") | {"model": model}, "[DONE]")
    reply.headers["X-Answered-By-Backup"] = "true"
    async with running_survey_app(lambda _req: reply) as client:
        response = await client.post("/next-question", json={"turns": ONE_TURN})

    assert lines_of(response) == [{"words": "How often?"}, {"done": True, "backup": backup}]


async def test_a_backups_reply_that_breaks_off_only_tells_the_error():
    reply = gateway_stream(piece(content="How "))
    reply.headers["X-Answered-By-Backup"] = "true"
    async with running_survey_app(lambda _req: reply) as client:
        response = await client.post("/next-question", json={"turns": ONE_TURN})

    assert [list(line) for line in lines_of(response)] == [["words"], ["error"]]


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


@pytest.mark.parametrize("body", [{}, {"model": ""}])
async def test_the_gateways_default_sends_no_model(body: dict):
    sent: list[dict] = []

    def stand_in_gateway(request: httpx.Request) -> httpx.Response:
        sent.append(json.loads(request.content))
        return gateway_reply()

    async with running_survey_app(stand_in_gateway) as client:
        response = await client.post("/next-question", json={"turns": ONE_TURN} | body)

    assert response.status_code == 200
    assert list(sent[0]) == ["messages", "stream"]


async def test_the_page_is_told_the_gateways_default_as_it_is_now():
    asked: list[httpx.Request] = []

    def stand_in_gateway(request: httpx.Request) -> httpx.Response:
        asked.append(request)
        return httpx.Response(200, json={"model": "gpt-6-luna" if len(asked) == 1 else "northwind-1"})

    async with running_survey_app(stand_in_gateway) as client:
        await client.get("/")
        assert asked == []  # the page doesn't wait for it
        first, after_a_change = await client.get("/default-model"), await client.get("/default-model")

    assert (first.json(), after_a_change.json()) == ({"model": "gpt-6-luna"}, {"model": "northwind-1"})
    assert str(asked[0].url) == "http://gateway.test/v1/default-model"
    assert asked[0].headers["Authorization"] == f"Bearer {TEST_KEY}"
    assert set(asked[0].extensions["timeout"].values()) == {DEFAULT_MODEL_TIMEOUT_SECONDS}


@pytest.mark.parametrize(
    "answer",
    [
        httpx.ConnectError("Connection refused"),
        httpx.ReadTimeout("too slow"),
        httpx.Response(401, json={"error": {"type": "invalid_key", "message": f"invalid key {TEST_KEY}"}}),
        httpx.Response(404, json={"detail": "Not Found"}),  # a gateway from before this address
        httpx.Response(200, text="<html>not the gateway</html>"),
        httpx.Response(200, json=["not the gateway"]),
        httpx.Response(200, json={"model": None}),
    ],
)
async def test_a_default_that_is_not_known_is_none_and_no_error(answer: httpx.Response | httpx.HTTPError):
    def stand_in_gateway(_request: httpx.Request) -> httpx.Response:
        if isinstance(answer, httpx.HTTPError):
            raise answer
        return answer

    async with running_survey_app(stand_in_gateway) as client:
        response = await client.get("/default-model")

    assert (response.status_code, response.json()) == (200, {"model": None})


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
