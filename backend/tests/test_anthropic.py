"""Task 26: Anthropic behind the same shape. A stand-in plays Anthropic."""
from decimal import Decimal
import json

import httpx
import pytest
from sqlalchemy import text

from tests.helpers import (
    StandInCompany,
    add_budget,
    budget_money,
    event_stream,
    only_part,
    running_gateway,
    send,
)

PRETEND_KEY = "sk-ant-pretend-key"
MODEL = "claude-haiku-5-5"


def event(kind: str, **fields) -> str:
    return f"event: {kind}\ndata: {json.dumps({'type': kind, **fields})}"


START = event("message_start", message={"usage": {"input_tokens": 11, "output_tokens": 1}})
STOP = event("message_stop")


def words(piece: str) -> str:
    return event("content_block_delta", index=0, delta={"type": "text_delta", "text": piece})


def ending(stop_reason: str | None = "end_turn", **usage) -> str:
    return event("message_delta", delta={"stop_reason": stop_reason}, usage={"output_tokens": 3} | usage)


def reply(stop_reason: str = "end_turn") -> httpx.Response:
    block_start = event("content_block_start", index=0, content_block={"type": "text", "text": ""})
    block_stop = event("content_block_stop", index=0)
    ping = event("ping")
    return event_stream(
        [START, block_start, ping, words("Hello"), words(" there"), block_stop, ending(stop_reason), STOP]
    )


@pytest.fixture
def anthropic(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", PRETEND_KEY)
    monkeypatch.setenv("OPENAI_API_KEY", "sk-pretend-openai-key")
    return StandInCompany(monkeypatch, reply())


@pytest.fixture
async def anthropic_app_key(engine, app_key):
    """The seeded app, with an Anthropic budget too."""
    await add_budget(engine, "anthropic")
    return app_key


async def test_changing_only_the_model_name_gives_a_reply_in_the_same_format(engine, anthropic_app_key, anthropic):
    await add_budget(engine, "openai")
    choice = {"delta": {"content": "Hello there"}, "finish_reason": "stop"}
    usage = {"prompt_tokens": 11, "completion_tokens": 3}
    anthropic.reply = event_stream(
        [f"data: {json.dumps({'choices': [choice]})}", f"data: {json.dumps({'choices': [], 'usage': usage})}",
         "data: [DONE]"]
    )
    async with running_gateway() as client:
        from_openai = (await send(client, anthropic_app_key, model="gpt-6-luna")).json()
        anthropic.reply = reply()
        response = await send(client, anthropic_app_key, model=MODEL)

    assert response.status_code == 200
    from_anthropic = response.json()
    assert from_anthropic.pop("model") == MODEL
    assert from_openai.pop("model") == "gpt-6-luna"
    for body in (from_openai, from_anthropic):
        del body["id"], body["created"]
    assert from_anthropic == from_openai
    async with engine.connect() as conn:
        part = (await conn.execute(text("SELECT * FROM parts WHERE company = 'anthropic'"))).one()
    assert (part.model, part.tokens_in, part.tokens_out) == (MODEL, 11, 3)
    assert part.real_cost == Decimal("0.0000023")  # 11 and 3 tokens at the test price list
    assert await budget_money(engine, "anthropic") == (part.real_cost, 0)


async def test_what_anthropic_is_sent(anthropic_app_key, anthropic):
    messages = [
        {"role": "system", "content": "Be brief."},
        {"role": "user", "content": "Hi"},
        {"role": "assistant", "content": "Hello"},
        {"role": "system", "content": "Answer in French."},
        {"role": "user", "content": "Again"},
    ]
    async with running_gateway() as client:
        response = await client.post(
            "/v1/chat/completions",
            headers={"Authorization": f"Bearer {anthropic_app_key}"},
            json={"model": MODEL, "messages": messages, "temperature": 0.2},
        )

    [sent] = anthropic.sent
    assert str(sent.url) == "https://api.anthropic.com/v1/messages"
    assert json.loads(sent.content) == {
        "model": MODEL,
        "system": [{"type": "text", "text": "Be brief."}, {"type": "text", "text": "Answer in French."}],
        "messages": [messages[1], messages[2], messages[4]],
        "max_tokens": 500,  # the short reply limit, as the app asked for none
        "thinking": {"type": "disabled"},
        "stream": True,
    }
    assert sent.headers["x-api-key"] == PRETEND_KEY
    assert sent.headers["anthropic-version"] == "2026-10-21"
    assert PRETEND_KEY not in response.text


async def test_only_system_messages_are_left_to_anthropic_to_refuse(anthropic_app_key, anthropic):
    anthropic.reply = httpx.Response(400, json={"error": {"message": "messages: at least one is required"}})
    async with running_gateway() as client:
        response = await client.post(
            "/v1/chat/completions",
            headers={"Authorization": f"Bearer {anthropic_app_key}"},
            json={"model": MODEL, "messages": [{"role": "system", "content": "Be brief."}]},
        )

    assert json.loads(anthropic.sent[0].content)["messages"] == []
    assert response.status_code == 502


async def test_the_last_counts_reported_are_saved_and_not_added_up(engine, anthropic_app_key, anthropic):
    anthropic.reply = event_stream(
        [START, words("Hi"), ending(None, output_tokens=2), ending(input_tokens=12, output_tokens=5),
         ending(input_tokens=None, output_tokens=6), STOP]
    )
    async with running_gateway() as client:
        await send(client, anthropic_app_key, model=MODEL)

    part = await only_part(engine)
    assert (part.tokens_in, part.tokens_out) == (12, 6)


@pytest.mark.parametrize(
    ("stop_reason", "finish_reason"),
    [
        ("max_tokens", "length"),
        ("model_context_window_exceeded", "length"),
        ("refusal", "content_filter"),
        ("a_new_reason", "a_new_reason"),
    ],
)
async def test_why_the_reply_ended_is_said_in_openais_words(anthropic_app_key, anthropic, stop_reason, finish_reason):
    anthropic.reply = reply(stop_reason)
    async with running_gateway() as client:
        response = await send(client, anthropic_app_key, model=MODEL)

    assert response.json()["choices"][0]["finish_reason"] == finish_reason


def _error(status: int, message: str) -> httpx.Response:
    return httpx.Response(status, json={"type": "error", "error": {"type": "some_error", "message": message}})


@pytest.mark.parametrize(
    ("failing_reply", "error"),
    [
        (_error(401, "invalid x-api-key"), "401: Anthropic refused the key"),
        (_error(529, "Overloaded"), "529: Overloaded"),
        (
            event_stream([START, words("Hel"), event("error", error={"message": "Overloaded"})]),
            "Anthropic stopped in the middle of the reply: Overloaded",
        ),
        (event_stream([START, words("Hello"), ending()]), "Anthropic's reply was cut off before its end"),
        (event_stream([START, words("Hello"), STOP]), "Anthropic's reply ended without token counts"),
        (event_stream([words("Hello"), ending(), STOP]), "Anthropic's reply ended without token counts"),
    ],
)
async def test_a_failure_is_provider_failed_and_costs_nothing(
    engine, anthropic_app_key, anthropic, failing_reply, error
):
    anthropic.reply = failing_reply
    async with running_gateway() as client:
        response = await send(client, anthropic_app_key, model=MODEL)

    assert response.status_code == 502
    assert response.json()["error"]["message"] == "provider failed"
    part = await only_part(engine)
    assert (part.failed, part.error) == (True, error)
    assert await budget_money(engine, "anthropic") == (0, 0)
    assert len(anthropic.sent) == 1  # no retry


async def test_without_a_key_the_gateway_starts_names_it_and_only_anthropic_fails(
    engine, anthropic_app_key, anthropic, monkeypatch, capsys
):
    monkeypatch.delenv("ANTHROPIC_API_KEY")
    async with running_gateway() as client:
        warnings = capsys.readouterr().err
        assert "ANTHROPIC_API_KEY is missing" in warnings and "OPENAI_API_KEY" not in warnings
        assert (await send(client, anthropic_app_key)).status_code == 200  # Northwind
        response = await send(client, anthropic_app_key, model=MODEL)

    assert response.status_code == 502
    async with engine.connect() as conn:
        errors = await conn.scalars(text("SELECT error FROM parts WHERE failed"))
        assert errors.all() == ["ANTHROPIC_API_KEY is missing in .env"]
    assert anthropic.sent == []
