"""Task 25: OpenAI behind the same shape as the fake company. A stand-in plays OpenAI."""
from decimal import Decimal
import json

import httpx
import pytest
from sqlalchemy import text

from app.providers.base import ProviderError
from app.providers.openai import OpenAIProvider
from tests.helpers import running_gateway, send

PRETEND_KEY = "sk-pretend-openai-key"


def piece(content: str, finish_reason: str | None = None) -> dict:
    return {"choices": [{"index": 0, "delta": {"content": content}, "finish_reason": finish_reason}], "usage": None}


USAGE = {"choices": [], "usage": {"prompt_tokens": 11, "completion_tokens": 3, "total_tokens": 14}}


async def _in_small_blocks(body: bytes):
    for start in range(0, len(body), 7):  # a line arrives over several blocks, as on a network
        yield body[start : start + 7]


def stream(*events: dict, done: bool = True) -> httpx.Response:
    lines = [f"data: {json.dumps(event, ensure_ascii=False)}" for event in events] + (["data: [DONE]"] if done else [])
    return httpx.Response(200, content=_in_small_blocks("".join(f"{line}\n\n" for line in lines).encode()))


class StandInOpenAI:
    """Answers with `reply`, and keeps what it was sent."""

    def __init__(self) -> None:
        self.reply = stream(piece("Hello"), piece(" there"), piece("", "stop"), USAGE)
        self.sent: list[httpx.Request] = []

    def answer(self, request: httpx.Request) -> httpx.Response:
        self.sent.append(request)
        return self.reply


@pytest.fixture
def openai(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", PRETEND_KEY)
    company = StandInOpenAI()
    transport = httpx.MockTransport(company.answer)
    monkeypatch.setattr(
        httpx.AsyncHTTPTransport, "handle_async_request", lambda _, request: transport.handle_async_request(request)
    )
    return company


@pytest.fixture
async def openai_app_key(engine, app_key):
    """The seeded app, with an OpenAI budget too."""
    async with engine.begin() as conn:
        await conn.execute(text("INSERT INTO companies (name) VALUES ('openai') ON CONFLICT DO NOTHING"))
        budget_id = await conn.scalar(
            text("INSERT INTO budgets (app_id, company, monthly_amount) SELECT id, 'openai', 50 FROM apps RETURNING id")
        )
        await conn.execute(
            text("INSERT INTO budget_months (budget_id, starts_on, added) VALUES (:b, CURRENT_DATE, 50)"),
            {"b": budget_id},
        )
    return app_key


async def _part(engine):
    async with engine.connect() as conn:
        return (await conn.execute(text("SELECT * FROM parts"))).one()


async def _openai_money(engine):
    async with engine.connect() as conn:
        month = "SELECT spent, reserved FROM budget_months m JOIN budgets b ON b.id = m.budget_id"
        return (await conn.execute(text(f"{month} WHERE b.company = 'openai'"))).one()


async def test_pieces_become_one_reply_and_the_reported_tokens_are_saved(engine, openai_app_key, openai):
    async with running_gateway() as client:
        response = await send(client, openai_app_key, model="gpt-6-luna")

    assert response.status_code == 200
    body = response.json()
    assert body["model"] == "gpt-6-luna"
    assert body["choices"][0]["message"] == {"role": "assistant", "content": "Hello there"}
    assert body["choices"][0]["finish_reason"] == "stop"
    assert body["usage"] == {"prompt_tokens": 11, "completion_tokens": 3, "total_tokens": 14}
    part = await _part(engine)
    assert (part.company, part.model, part.tokens_in, part.tokens_out) == ("openai", "gpt-6-luna", 11, 3)
    assert part.real_cost == Decimal("0.0000023")  # 11 and 3 tokens at the test price list
    assert tuple(await _openai_money(engine)) == (part.real_cost, 0)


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
    assert set(sent.extensions["timeout"].values()) == {None}  # a silent company is waited for
    assert sent.headers["authorization"] == f"Bearer {PRETEND_KEY}"
    assert PRETEND_KEY not in response.text


async def test_line_break_characters_inside_a_reply_do_not_break_it(openai_app_key, openai):
    words = "one\u2028two\u2029three\x85four"
    openai.reply = stream(piece(words, "stop"), USAGE)
    async with running_gateway() as client:
        response = await send(client, openai_app_key, model="gpt-6-luna")

    assert response.json()["choices"][0]["message"]["content"] == words


async def test_a_reply_cut_at_the_limit_says_so(openai_app_key, openai):
    openai.reply = stream(piece("Hello"), piece("", "length"), USAGE)
    async with running_gateway() as client:
        response = await send(client, openai_app_key, model="gpt-6-luna", max_tokens=1)

    assert response.json()["choices"][0]["finish_reason"] == "length"


@pytest.mark.parametrize(
    ("reply", "error"),
    [
        (
            httpx.Response(401, json={"error": {"message": "Incorrect API key provided: sk-pre***key."}}),
            "401: OpenAI refused the key",
        ),
        (
            httpx.Response(429, json={"error": {"message": "The balance is depleted."}}),
            "429: The balance is depleted.",
        ),
        (httpx.Response(502, text="<html>proxy</html>"), "502: Bad Gateway"),
        (
            stream(piece("Hel"), {"error": {"message": "The server had an error."}}, done=False),
            "OpenAI stopped in the middle of the reply: The server had an error.",
        ),
        (stream(piece("Hel"), done=False), "OpenAI's reply was cut off before its end"),
        (stream(piece("Hello", "stop"), USAGE, done=False), "OpenAI's reply was cut off before its end"),
        (stream(piece("Hello", "stop")), "OpenAI's reply ended without token counts"),
    ],
)
async def test_a_failure_is_provider_failed_and_costs_nothing(engine, openai_app_key, openai, reply, error):
    openai.reply = reply
    async with running_gateway() as client:
        response = await send(client, openai_app_key, model="gpt-6-luna")

    assert response.status_code == 502
    assert response.json()["error"]["message"] == "provider failed"
    part = await _part(engine)
    assert (part.failed, part.error) == (True, error)
    assert tuple(await _openai_money(engine)) == (0, 0)
    assert len(openai.sent) == 1  # no retry


async def test_without_a_key_the_gateway_starts_names_it_and_only_openai_fails(
    engine, openai_app_key, openai, monkeypatch, capsys
):
    monkeypatch.delenv("OPENAI_API_KEY")
    async with running_gateway() as client:
        assert "OPENAI_API_KEY is missing" in capsys.readouterr().err
        assert (await send(client, openai_app_key)).status_code == 200  # Northwind
        response = await send(client, openai_app_key, model="gpt-6-luna")

    assert response.status_code == 502
    assert response.json()["error"]["message"] == "provider failed"
    async with engine.connect() as conn:
        errors = await conn.scalars(text("SELECT error FROM parts WHERE failed"))
        assert errors.all() == ["OPENAI_API_KEY is missing in .env"]
    assert openai.sent == []


async def test_the_connection_to_openai_is_closed_when_the_gateway_stops(openai):
    async with running_gateway() as client:
        provider = client.app.state.providers["openai"]

    with pytest.raises(ProviderError):
        await provider.chat("gpt-6-luna", [{"role": "user", "content": "Hi"}])
    assert openai.sent == []


async def test_a_test_cannot_reach_the_real_openai():
    with pytest.raises(ProviderError, match="AssertionError"):
        await OpenAIProvider(PRETEND_KEY).chat("gpt-6-luna", [{"role": "user", "content": "Hi"}])
