"""Task 25: OpenAI behind the same shape as the fake provider. A stand-in plays OpenAI."""
import asyncio
from decimal import Decimal
import json

import httpx
import pytest
from sqlalchemy import text

from app.services.providers.base import ProviderError
from app.services.providers.openai import OpenAIProvider
from tests.helpers import (
    NORTHWIND_PRICE,
    StandInProvider,
    add_budget,
    budget_money,
    event_stream,
    failures,
    mark_down,
    only_attempt,
    query_rows,
    refusal_of,
    running_gateway,
    send,
)

PRETEND_KEY = "sk-pretend-openai-key"


def piece(content: str, finish_reason: str | None = None) -> dict:
    return {"choices": [{"index": 0, "delta": {"content": content}, "finish_reason": finish_reason}], "usage": None}


USAGE = {"choices": [], "usage": {"prompt_tokens": 11, "completion_tokens": 3, "total_tokens": 14}}


def stream(*events: dict, done: bool = True) -> httpx.Response:
    lines = [f"data: {json.dumps(event, ensure_ascii=False)}" for event in events]
    return event_stream(lines + (["data: [DONE]"] if done else []))


@pytest.fixture
def openai(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", PRETEND_KEY)
    return StandInProvider(monkeypatch, stream(piece("Hello"), piece(" there"), piece("", "stop"), USAGE))


@pytest.fixture
async def openai_app_key(engine, app_key):
    """The seeded app, with an OpenAI budget too."""
    await add_budget(engine, "openai")
    return app_key


async def test_pieces_become_one_reply_and_the_reported_tokens_are_saved(engine, openai_app_key, openai):
    async with running_gateway() as client:
        response = await send(client, openai_app_key, model="gpt-6-luna")

    assert response.status_code == 200
    body = response.json()
    assert body["model"] == "gpt-6-luna"
    assert body["choices"][0]["message"] == {"role": "assistant", "content": "Hello there"}
    assert body["choices"][0]["finish_reason"] == "stop"
    assert body["usage"] == {"prompt_tokens": 11, "completion_tokens": 3, "total_tokens": 14}
    attempt = await only_attempt(engine)
    assert (attempt.provider, attempt.model_name) == ("openai", "gpt-6-luna")
    assert (attempt.input_tokens, attempt.output_tokens) == (11, 3)
    assert attempt.real_cost == Decimal("0.0000023")  # 11 and 3 tokens at the test price list
    assert await budget_money(engine, "openai") == (attempt.real_cost, 0)


async def test_what_openai_is_sent_has_thinking_off_and_no_extras(openai_app_key, openai):
    async with running_gateway() as client:
        response = await send(client, openai_app_key, model="gpt-6-luna", max_tokens=50, temperature=0.2)

    [sent] = openai.sent
    assert str(sent.url) == "https://api.openai.com/v1/chat/completions"
    assert json.loads(sent.content) == {
        "model": "gpt-6-luna",
        "messages": [{"role": "user", "content": "Hi"}],
        "max_completion_tokens": 50,
        "reasoning_effort": "none",
        "stream": True,
        "stream_options": {"include_usage": True},
    }
    # Only for connecting. After that the gateway has its own, for the words.
    assert sent.extensions["timeout"] == {"connect": 5, "read": None, "write": None, "pool": None}
    assert sent.headers["authorization"] == f"Bearer {PRETEND_KEY}"
    assert PRETEND_KEY not in response.text


async def test_line_break_characters_inside_a_reply_do_not_break_it(openai_app_key, openai):
    words = "one\u2028two\u2029three\x85four"
    openai.reply = stream(piece(words, "stop"), USAGE)
    async with running_gateway() as client:
        response = await send(client, openai_app_key, model="gpt-6-luna")

    assert response.json()["choices"][0]["message"]["content"] == words


def _error(status: int, message: str, **fields) -> httpx.Response:
    return httpx.Response(status, json={"error": {"message": message, "type": None, "code": None} | fields})


async def test_a_reply_cut_at_the_limit_says_so(openai_app_key, openai):
    openai.reply = stream(piece("Hello"), piece("", "length"), USAGE)
    async with running_gateway() as client:
        response = await send(client, openai_app_key, model="gpt-6-luna", max_tokens=1)

    assert response.json()["choices"][0]["finish_reason"] == "length"


class _BreaksOff(httpx.AsyncByteStream):
    """A body of which nothing arrives: the connection breaks."""

    async def __aiter__(self):
        raise httpx.ReadError("connection reset")
        yield


class _NeverArrives(httpx.AsyncByteStream):
    async def __aiter__(self):
        await asyncio.Event().wait()
        yield


@pytest.mark.parametrize(
    ("reply", "kind", "error"),
    [
        (
            httpx.Response(401, json={"error": {"message": "Incorrect API key provided: sk-pre***key."}}),
            "key_refused",
            "401: OpenAI refused the key",
        ),
        (_error(403, "Country not supported."), "key_refused", "403: Country not supported."),
        (_error(429, "Rate limit reached.", code="rate_limit_exceeded"), "too_fast", "429: Rate limit reached."),
        # Out of money, with the same number.
        (
            _error(429, "The balance is depleted.", type="billing_error", code="credit_balance_exhausted"),
            "out_of_money",
            "429: The balance is depleted.",
        ),
        (
            _error(429, "You exceeded your current quota.", type="insufficient_quota", code="insufficient_quota"),
            "out_of_money",
            "429: You exceeded your current quota.",
        ),
        (_error(429, "Limit.", code="project_spend_limit_exceeded"), "out_of_money", "429: Limit."),
        (_error(408, "Too slow."), "hiccup", "408: Too slow."),
        (_error(500, "The server had an error."), "hiccup", "500: The server had an error."),
        (_error(418, "Never heard of it."), "hiccup", "418: Never heard of it."),
        # Not in OpenAI's own shape.
        (httpx.Response(502, text="<html>proxy</html>"), "hiccup", "502: Bad Gateway"),
        (httpx.Response(429, json={"error": "slow down"}), "too_fast", "429: Too Many Requests"),
        (httpx.Response(429, json=["slow down"]), "too_fast", "429: Too Many Requests"),
        (_error(429, "Limit.", code=["a list"]), "too_fast", "429: Limit."),
        (httpx.Response(429, stream=_BreaksOff()), "too_fast", "429: Too Many Requests"),
        (httpx.Response(429, stream=_NeverArrives()), "too_fast", "429: Too Many Requests"),
        (
            stream({"error": "no reason"}, done=False),
            "hiccup",
            "OpenAI stopped in the middle of the reply: it gave no reason",
        ),
    ],
)
async def test_a_failure_is_provider_failed_and_costs_nothing(engine, openai_app_key, openai, reply, kind, error):
    openai.reply = reply
    async with running_gateway() as client:
        await mark_down(client, "anthropic")  # the backup
        response = await send(client, openai_app_key, model="gpt-6-luna")

    assert response.status_code == 502
    assert response.json()["error"]["message"] == "provider failed"
    tries = 2 if kind == "hiccup" else 1
    assert await failures(engine) == [(kind, error)] * tries
    assert len(openai.sent) == tries
    assert await budget_money(engine, "openai") == (0, 0)


async def assert_half_a_reply_is_paid_for(engine, provider, kind, error, tokens) -> None:
    """Every try at this provider failed like this, took these tokens in and out, and its budget paid for them."""
    tries = 2 if kind == "hiccup" else 1
    assert await failures(engine) == [(kind, error)] * tries
    saved = await query_rows(engine, "SELECT input_tokens, output_tokens, real_cost FROM request_attempts")
    cost = NORTHWIND_PRICE.cost(*tokens)  # the test price list has one price for all
    assert saved == [(*tokens, cost)] * tries
    assert await budget_money(engine, provider) == (cost * tries, 0)


@pytest.mark.parametrize(
    ("reply", "kind", "error", "tokens"),
    [
        (
            stream(piece("Hel"), {"error": {"message": "The server had an error."}}, done=False),
            "hiccup",
            "OpenAI stopped in the middle of the reply: The server had an error.",
            (1, 1),
        ),
        (
            stream(piece("Hel"), {"error": {"message": "Slow down.", "type": "rate_limit_error"}}, done=False),
            "too_fast",
            "OpenAI stopped in the middle of the reply: Slow down.",
            (1, 1),
        ),
        (stream(piece("Hel"), done=False), "hiccup", "OpenAI's reply was cut off before its end", (1, 1)),
        (stream(piece("Hello", "stop")), "hiccup", "OpenAI's reply ended without token counts", (1, 2)),
        # The counts it told, not an estimate.
        (
            stream(piece("Hello", "stop"), USAGE, done=False),
            "hiccup",
            "OpenAI's reply was cut off before its end",
            (11, 3),
        ),
    ],
)
async def test_half_a_reply_is_paid_for(engine, openai_app_key, openai, reply, kind, error, tokens):
    openai.reply = reply
    async with running_gateway() as client:
        await mark_down(client, "anthropic")  # the backup
        response = await send(client, openai_app_key, model="gpt-6-luna")

    assert response.status_code == 502
    await assert_half_a_reply_is_paid_for(engine, "openai", kind, error, tokens)


@pytest.mark.parametrize(
    ("reply", "error", "message"),
    [
        (_error(400, "Unknown role."), "400: Unknown role.", "bad request: Unknown role."),
        (_error(404, "No such model."), "404: No such model.", "bad request: No such model."),
        (httpx.Response(400, json={"error": {"message": None}}), "400: Bad Request", "bad request: Bad Request"),
    ],
)
async def test_a_request_it_cannot_read_comes_back_with_its_words(
    engine, openai_app_key, openai, reply, error, message
):
    openai.reply = reply
    async with running_gateway() as client:
        response = await send(client, openai_app_key, model="gpt-6-luna")

    assert refusal_of(response) == (400, "bad_request", message)
    assert await failures(engine) == [("written_wrong", error)]
    assert len(openai.sent) == 1  # no retry, and nothing to the backup
    assert await budget_money(engine, "openai") == (0, 0)


async def test_without_a_key_the_gateway_starts_names_it_and_only_openai_fails(
    engine, openai_app_key, openai, monkeypatch, capsys
):
    monkeypatch.delenv("OPENAI_API_KEY")
    async with running_gateway() as client:
        assert "OPENAI_API_KEY is missing" in capsys.readouterr().err
        assert (await send(client, openai_app_key)).status_code == 200  # Northwind
        await mark_down(client, "anthropic")  # the backup
        response = await send(client, openai_app_key, model="gpt-6-luna")

    assert response.status_code == 502
    assert response.json()["error"]["message"] == "provider failed"
    async with engine.connect() as conn:
        errors = await conn.execute(text("SELECT failure_kind, error_message FROM request_attempts WHERE is_failed"))
        assert errors.all() == [("key_refused", "OPENAI_API_KEY is missing in .env")]
    assert openai.sent == []


async def test_spaces_around_a_key_are_not_part_of_it(openai_app_key, openai, monkeypatch, capsys):
    monkeypatch.setenv("OPENAI_API_KEY", f"  {PRETEND_KEY} ")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "   ")
    async with running_gateway() as client:
        assert "ANTHROPIC_API_KEY is missing" in capsys.readouterr().err  # only spaces is no key
        await send(client, openai_app_key, model="gpt-6-luna")

    assert openai.sent[0].headers["authorization"] == f"Bearer {PRETEND_KEY}"


async def test_the_connection_to_openai_is_closed_when_the_gateway_stops(openai):
    async with running_gateway() as client:
        provider = client.app.state.providers["openai"]

    with pytest.raises(ProviderError):
        await provider.chat("gpt-6-luna", [{"role": "user", "content": "Hi"}])
    assert openai.sent == []


async def test_a_test_cannot_reach_the_real_openai():
    with pytest.raises(ProviderError, match="AssertionError"):
        await OpenAIProvider(PRETEND_KEY).chat("gpt-6-luna", [{"role": "user", "content": "Hi"}])
