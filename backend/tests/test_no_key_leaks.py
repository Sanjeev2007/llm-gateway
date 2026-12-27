"""The real keys never show up in the replies, the request log or the server log (task 27, US-03).

An app's own key never shows up in the database or the server log either (tasks 46 to 48), nor does a part
of it that an admin searches for (task 55).
"""
import logging
import traceback

import httpx
import pytest
from sqlalchemy import select

from app.core.key_cleaning import without_real_keys
from app.core.key_lock import fingerprint_of
from app.models import Base
from tests.helpers import StandInProvider, add_budget, event_stream, failures, running_gateway, send, sign_up
from tests.test_anthropic import START, STOP, ending, words
from tests.test_openai import USAGE, piece, stream

OPENAI_KEY = "sk-pretend-openai-key"
ANTHROPIC_KEY = "sk-ant-pretend-key"
BOTH_KEYS = f"{OPENAI_KEY} and {ANTHROPIC_KEY}"
ERROR = {"type": "error", "error": {"message": f"These keys have no access: {BOTH_KEYS}."}}


@pytest.fixture
def stand_in(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", OPENAI_KEY)
    monkeypatch.setenv("ANTHROPIC_API_KEY", ANTHROPIC_KEY)
    return StandInProvider(monkeypatch, httpx.Response(500))


@pytest.fixture
def full_server_log(caplog, monkeypatch):
    """All that is logged, down to the smallest detail."""
    for logger in logging.Logger.manager.loggerDict.values():
        # Alembic, which made the test tables, turned off every logger that existed then.
        if isinstance(logger, logging.Logger):
            monkeypatch.setattr(logger, "disabled", False)
    caplog.set_level(logging.DEBUG)
    return caplog


@pytest.fixture
async def full_app_key(engine, app_key):
    """The seeded app, with a budget at both real providers too."""
    await add_budget(engine, "openai")
    await add_budget(engine, "anthropic")
    return app_key


def reply_of(model: str, *pieces: str) -> httpx.Response:
    if model == "gpt-6-luna":
        return stream(*(piece(text) for text in pieces), piece("", "stop"), USAGE)
    return event_stream([START, *(words(text) for text in pieces), ending(), STOP])


def connection_error() -> httpx.Response:
    """The connection breaks while the reply is read, with the request's header in the error's text."""

    async def broken():
        yield b"\n"
        raise httpx.LocalProtocolError(f"Illegal header value b'Bearer {BOTH_KEYS}'")

    return httpx.Response(200, content=broken())


async def everything_saved(engine) -> str:
    async with engine.connect() as conn:
        return "\n".join([str((await conn.execute(select(table))).all()) for table in Base.metadata.sorted_tables])


def assert_no_key(text: str) -> None:
    assert OPENAI_KEY not in text
    assert ANTHROPIC_KEY not in text


async def test_no_real_key_in_the_replies_the_database_or_the_server_log(
    engine, full_app_key, stand_in, full_server_log, capsys
):
    responses = []
    async with running_gateway() as client:
        for model in ("gpt-6-luna", "claude-haiku-5-5"):
            for reply in (
                reply_of(model, "Hello", " there"),
                reply_of(model, "Your keys: sk-pretend-", f"openai-key and {ANTHROPIC_KEY}"),
                httpx.Response(401, json=ERROR),  # what a wrong key in .env gets
                httpx.Response(403, json=ERROR),
                httpx.Response(400, json=ERROR),
                event_stream([f"data: {httpx.Response(200, json=ERROR).text}"]),
                connection_error(),
            ):
                stand_in.reply = reply
                responses.append(await send(client, full_app_key, model=model))
        # An app that still sends the provider's key instead of its gateway key.
        responses.append(await send(client, OPENAI_KEY, model="gpt-6-luna"))

    assert [response.status_code for response in responses] == [200, 200, 502, 502, 400, 502, 502] * 2 + [401]
    replies = "\n".join(f"{response.headers} {response.text}" for response in responses)
    saved = await everything_saved(engine)
    printed = capsys.readouterr()
    logged = full_server_log.text + printed.out + printed.err
    for text in (replies, saved, logged):
        assert_no_key(text)
    # The rest of the provider's words is kept, so the search above looked at the right texts.
    assert "Your keys: [key removed] and [key removed]" in replies
    for text in (saved, logged):
        assert text.count("These keys have no access: [key removed] and [key removed].") >= 4


@pytest.mark.parametrize("reply", [httpx.Response(403, json=ERROR), connection_error()])
async def test_no_real_key_in_the_traceback_if_saving_the_failure_fails_too(
    full_app_key, stand_in, monkeypatch, reply
):
    async def database_down(*args, **kwargs):
        raise RuntimeError("the database is down")

    monkeypatch.setattr("app.services.gateway.fail_attempt", database_down)
    stand_in.reply = reply
    async with running_gateway() as client:
        with pytest.raises(RuntimeError) as crash:
            await send(client, full_app_key, model="gpt-6-luna")

    # What the server prints for a crash: this error and the ones that led to it.
    printed = "".join(traceback.format_exception(crash.value))
    assert "ProviderError" in printed
    assert_no_key(printed)


async def test_an_empty_key_leaves_the_providers_words_as_they_are(engine, full_app_key, stand_in, monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "")
    stand_in.reply = httpx.Response(429, json={"error": {"message": "Too many requests."}})
    async with running_gateway() as client:
        await send(client, full_app_key, model="claude-haiku-5-5")

    assert await failures(engine) == [
        ("too_fast", "429: Too many requests."), ("key_refused", "OPENAI_API_KEY is missing in .env"),
    ]


def test_a_key_typed_with_a_space_around_it_is_found_without_it(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", f"{OPENAI_KEY} ")
    assert without_real_keys(f"Wrong key: {OPENAI_KEY}.") == "Wrong key: [key removed]."


async def test_no_gateway_key_in_the_database_the_server_log_or_a_refusal(engine, app_key, full_server_log, capsys):
    refusals = []
    async with running_gateway() as client:
        await sign_up(client)
        address = "/api/apps/1/key"
        await client.post(f"{address}/cancel", json={"key_id": 1})
        new_key = (await client.post(f"{address}/create")).json()["key"]
        assert (await client.post(f"{address}/show")).json() == {"key": new_key}
        sent = (await send(client, new_key)).json()["id"]
        assert (await client.post(f"/api/requests/{sent}/key/show")).json() == {"key": new_key}
        refusals.append(await client.post(f"{address}/create"))
        refusals.append(await send(client, app_key))

    assert [refusal.status_code for refusal in refusals] == [409, 401]
    printed = capsys.readouterr()
    everything = [await everything_saved(engine), full_server_log.text, printed.out, printed.err]
    everything += [refusal.text for refusal in refusals]
    for text in everything:
        assert app_key not in text
        assert new_key not in text
    # A fingerprint is only where it finds the key.
    for text in everything[1:]:
        assert fingerprint_of(app_key) not in text
        assert fingerprint_of(new_key) not in text


async def test_no_searched_part_of_a_key_in_the_database_the_server_log_or_a_refusal(
    engine, app_key, full_server_log, capsys
):
    part = app_key[10:30]
    async with running_gateway() as client:
        await sign_up(client)
        found = await client.post("/api/keys/search", json={"part": part})
        refused = await client.post("/api/keys/search", json={"part": [part]})
        # The same text typed in the box, before Enter.
        typed = await client.post("/api/apps/search", json={"search": part})
        refused_typed = await client.post("/api/apps/search", json={"search": [part]})

    assert found.json()["matches"] == [{"app_id": 1, "cancelled": False}]
    assert typed.json()["apps"] == []
    assert (refused.status_code, refused_typed.status_code) == (400, 400)
    printed = capsys.readouterr()
    saved = await everything_saved(engine)
    assert "key_looked_at" in saved
    answers = (found.text, refused.text, typed.text, refused_typed.text)
    for text in (*answers, saved, full_server_log.text, printed.out, printed.err):
        assert part not in text
