"""Tasks 71 and 72: a provider that's silent or writes for too long is given up on, and the backup answers (US-12)."""
import asyncio
from contextlib import asynccontextmanager, suppress
import re

import httpx
import pytest

from app.core.settings import ReplyTimeouts, SettingsError, load_settings
from app.services.limits import longest_request
from app.services.next_try import RETRY_AFTER_SECONDS
from app.services.providers.anthropic import AnthropicProvider
from app.services.providers.base import ProviderChunk, ProviderError
from app.services.providers.northwind import NorthwindProvider
from app.services.providers.openai import OpenAIProvider
from tests.helpers import (
    NORTHWIND_PRICE,
    FakeProvider,
    StandInProvider,
    TakesTurns,
    add_budget,
    answers_with,
    budget_money,
    failures,
    make_settings,
    query_rows,
    running_gateway,
    send,
    write_settings_file,
)
from tests.test_anthropic import reply as anthropics_reply
from tests.test_next_try import tries_of
from tests.test_openai import USAGE, piece, stream

HI = [{"role": "user", "content": "Hi"}]


@pytest.fixture
async def key(engine, app_key):
    """The seeded app, with a budget at Northwind's backup too."""
    await add_budget(engine, "openai")
    return app_key


def northwind_on(mode: str) -> NorthwindProvider:
    northwind = NorthwindProvider()
    northwind.mode = mode
    return northwind


class SignsOfLife(FakeProvider):
    """Sends its pieces, then for ever ones without any words in them."""

    async def stream_chat(self, model, messages, max_tokens=500):
        async for chunk in super().stream_chat(model, messages, max_tokens):
            yield chunk
        while True:
            yield ProviderChunk(text="")
            await asyncio.sleep(0.01)


class Slow(FakeProvider):
    """Writes this many words, one every 0.05 seconds."""

    def __init__(self, words: int) -> None:
        super().__init__(*[ProviderChunk(text="word ")] * words)

    async def stream_chat(self, model, messages, max_tokens=500):
        async for chunk in super().stream_chat(model, messages, max_tokens):
            await asyncio.sleep(0.05)
            yield chunk


async def seconds_of_the_failed_try(engine) -> float:
    query = "SELECT extract(epoch FROM ended_at - created_at)::float FROM request_attempts WHERE is_failed"
    [(seconds,)] = await query_rows(engine, query)
    return seconds


# --- Task 71: the reply never starts ---


@pytest.mark.parametrize("silent", [northwind_on("never_starts"), SignsOfLife()])
async def test_the_backup_takes_over_when_no_words_come(engine, key, silent):
    northwind = TakesTurns(silent)  # a retry would fail this test
    settings = make_settings(reply_timeouts=ReplyTimeouts(first_words=0.3))
    async with running_gateway(settings, providers={"northwind": northwind, "openai": answers_with(1, 1)}) as client:
        response = await send(client, key)

    assert (response.status_code, response.json()["model"]) == (200, "gpt-6-luna")
    assert await failures(engine) == [("silent", "no words within 0.3 seconds (timeout)")]
    assert [(provider, kind) for provider, kind, _ in await tries_of(engine)] == [
        ("northwind", "silent"), ("openai", None),
    ]
    assert await budget_money(engine, "northwind") == (0, 0)
    assert 0.3 <= await seconds_of_the_failed_try(engine) < 2


REAL_CALL = httpx.AsyncHTTPTransport.handle_async_request  # conftest.py refuses it during the tests


@asynccontextmanager
async def calling_this_computer(provider_class, answer, scheme="http"):
    """A real provider's code that calls a server on this computer, which answers each connection like this."""
    # At its end the server waits for its connections. The timeout is for when one is never closed, so that the test fails.
    async with asyncio.timeout(20), await asyncio.start_server(answer, "127.0.0.1", 0, backlog=128) as server:
        provider = provider_class("a pretend key")
        provider.client.base_url = f"{scheme}://127.0.0.1:{server.sockets[0].getsockname()[1]}"
        with pytest.MonkeyPatch.context() as patch:
            patch.setattr(httpx.AsyncHTTPTransport, "handle_async_request", REAL_CALL)
            yield provider
        await provider.close()


FIRST_PIECE = b'data: {"choices": [{"delta": {"content": "Hel"}}]}\n\n'


@pytest.mark.parametrize("written", [b"", b"HTTP/1.1 200 OK\r\n\r\n" + FIRST_PIECE])
async def test_giving_up_closes_the_connection_so_the_provider_stops_writing(written):
    hung_up = asyncio.Event()

    async def fall_silent(reader, writer):
        writer.write(written)
        await reader.read()  # until the other side hangs up
        hung_up.set()
        writer.close()

    async with calling_this_computer(OpenAIProvider, fall_silent) as provider:
        with pytest.raises(ProviderError, match="timeout") as silent:
            await provider.chat("gpt-6-luna", HI, timeouts=ReplyTimeouts(first_words=0.5, silence=0.1))
        assert (silent.value.kind, silent.value.words_received) == ("silent", "Hel" if written else "")
        await asyncio.wait_for(hung_up.wait(), timeout=5)


async def test_a_connection_that_is_never_made_is_a_hiccup_and_not_silence(monkeypatch):
    monkeypatch.setattr("app.services.providers.http_provider.CONNECT_SECONDS", 0.2)

    async def never_greets_back(reader, writer):
        await reader.read()
        writer.close()

    async with calling_this_computer(OpenAIProvider, never_greets_back, scheme="https") as provider:
        with pytest.raises(ProviderError, match="ConnectTimeout") as failure:
            await provider.chat("gpt-6-luna", HI)
    assert failure.value.kind == "hiccup"


async def test_more_than_100_requests_at_once_reach_the_provider():
    all_here = asyncio.Barrier(101)
    body = b"".join([block async for block in stream(piece("Hello", "stop"), USAGE).stream])

    async def answer_when_all_are_here(reader, writer):
        await reader.readuntil(b"\r\n\r\n")
        await all_here.wait()
        writer.write(b"HTTP/1.1 200 OK\r\nConnection: close\r\n\r\n" + body)
        writer.close()

    async with calling_this_computer(OpenAIProvider, answer_when_all_are_here) as provider:
        results = await asyncio.gather(*[provider.chat("gpt-6-luna", HI) for _ in range(101)])
    assert {result.reply for result in results} == {"Hello"}


def test_the_timeouts_come_from_the_settings_file(tmp_path):
    changed = load_settings(write_settings_file(tmp_path, reply_timeouts={"first_words": 2.5, "total": 90}))
    assert changed.reply_timeouts == ReplyTimeouts(first_words=2.5, silence=10, total=90)


def test_an_older_settings_file_has_the_usual_timeouts(tmp_path):
    assert load_settings(write_settings_file(tmp_path, reply_timeouts=None)).reply_timeouts == ReplyTimeouts()
    assert ReplyTimeouts() == ReplyTimeouts(first_words=10, silence=10, total=60)


@pytest.mark.parametrize(
    "wrong", [{"first_words": 0}, {"first_words": "10"}, {"first_words": True}, {"first_word": 10}, 10]
)
def test_a_timeout_that_makes_no_sense_stops_the_start(tmp_path, wrong):
    with pytest.raises(SettingsError, match="reply_timeouts"):
        load_settings(write_settings_file(tmp_path, reply_timeouts=wrong))


# --- Task 72: the reply stops, or runs too long ---


@pytest.mark.parametrize(
    ("asked", "timeouts", "error"),
    [
        (northwind_on("stops_halfway"), ReplyTimeouts(silence=0.3), "no new words for 0.3 seconds (timeout)"),
        (
            SignsOfLife(ProviderChunk(text="Hel")),
            ReplyTimeouts(silence=0.3),
            "no new words for 0.3 seconds (timeout)",
        ),
        (Slow(words=1000), ReplyTimeouts(total=0.3), "not finished after 0.3 seconds (timeout)"),
    ],
)
async def test_the_backup_takes_over_when_the_reply_stops_or_runs_too_long(engine, key, asked, timeouts, error):
    providers = {"northwind": TakesTurns(asked), "openai": answers_with(1, 1)}  # a retry would fail this test
    async with running_gateway(make_settings(reply_timeouts=timeouts), providers=providers) as client:
        response = await send(client, key)

    assert (response.status_code, response.json()["choices"][0]["message"]["content"]) == (200, "ok")
    assert await failures(engine) == [("silent", error)]
    assert 0.3 <= await seconds_of_the_failed_try(engine) < 2


async def test_a_slow_reply_that_keeps_coming_is_not_cut_off(engine, key):
    timeouts = ReplyTimeouts(first_words=0.6, silence=0.6)  # both shorter than the whole reply
    providers = {"northwind": Slow(words=20)}
    async with running_gateway(make_settings(reply_timeouts=timeouts), providers=providers) as client:
        response = await send(client, key)

    assert response.json()["choices"][0]["message"]["content"] == "word " * 20
    assert await failures(engine) == []


class _AfterTheEnd(httpx.AsyncByteStream):
    """A complete reply, and then the connection breaks, or stays open for ever."""

    def __init__(self, reply: httpx.Response, breaks: bool) -> None:
        self.reply = reply
        self.breaks = breaks

    async def __aiter__(self):
        async for block in self.reply.stream:
            yield block
        if self.breaks:
            raise httpx.RemoteProtocolError("peer closed connection without sending complete message body")
        await asyncio.Event().wait()


@pytest.mark.parametrize("breaks", [True, False])
@pytest.mark.parametrize(
    ("provider", "model", "complete"),
    [
        ("openai", "gpt-6-luna", stream(piece("Hello"), piece(" there", "stop"), USAGE)),
        ("anthropic", "claude-haiku-5-5", anthropics_reply()),
    ],
)
async def test_a_complete_reply_counts_whatever_the_connection_does_after_it(
    engine, app_key, monkeypatch, provider, model, complete, breaks
):
    monkeypatch.setattr("app.services.providers.http_provider.REST_SECONDS", 0.3)
    monkeypatch.setenv("OPENAI_API_KEY", "sk-pretend-openai-key")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-pretend-key")
    await add_budget(engine, provider)
    stand_in = StandInProvider(monkeypatch, httpx.Response(200, stream=_AfterTheEnd(complete, breaks)))
    # The gateway's own patience ends before that of the provider's code: that mustn't matter now.
    async with running_gateway(make_settings(reply_timeouts=ReplyTimeouts(silence=0.1))) as client:
        response = await send(client, app_key, model=model)

    assert (response.status_code, response.json()["choices"][0]["message"]["content"]) == (200, "Hello there")
    assert len(stand_in.sent) == 1
    cost = NORTHWIND_PRICE.cost(11, 3)  # the test price list has one price for all
    assert await tries_of(engine) == [(provider, None, cost)]
    assert await budget_money(engine, provider) == (cost, 0)


@pytest.mark.parametrize(
    ("provider_class", "complete"),
    [(OpenAIProvider, stream(piece("Hello there", "stop"), USAGE)), (AnthropicProvider, anthropics_reply())],
)
async def test_after_a_complete_reply_its_connection_is_used_again(provider_class, complete):
    connections = 0
    body = b"".join([block async for block in complete.stream])

    async def answer_each_request(reader, writer):
        nonlocal connections
        connections += 1
        with suppress(asyncio.IncompleteReadError):  # the other side hung up
            while head := await reader.readuntil(b"\r\n\r\n"):
                await reader.readexactly(int(re.search(rb"content-length: (\d+)", head.lower())[1]))
                writer.write(b"HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\n\r\n%x\r\n%s\r\n" % (len(body), body))
                await writer.drain()
                await asyncio.sleep(0.05)  # so that the end comes apart from the reply
                writer.write(b"0\r\n\r\n")
        writer.close()

    async with calling_this_computer(provider_class, answer_each_request) as provider:
        for _ in range(2):
            assert (await provider.chat("a model", HI)).reply == "Hello there"
    assert connections == 1


@pytest.mark.parametrize("total", [0.1, 60, 600])
def test_all_the_tries_of_a_request_fit_in_the_time_its_apps_limits_count_it(total):
    assert 3 * total + RETRY_AFTER_SECONDS < longest_request(ReplyTimeouts(total=total)).total_seconds()
