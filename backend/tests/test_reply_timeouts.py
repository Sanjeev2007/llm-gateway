"""Tasks 71 and 72: a provider that's silent or writes for too long is given up on, and the backup answers (US-12)."""
import asyncio

import httpx
import pytest

from app.core.settings import ReplyTimeouts, SettingsError, load_settings
from app.services.next_try import RETRY_AFTER_SECONDS
from app.services.providers.base import ProviderChunk, ProviderError
from app.services.providers.northwind import NorthwindProvider
from app.services.providers.openai import OpenAIProvider
from tests.helpers import (
    FakeProvider,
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
from tests.test_next_try import tries_of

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


class _ToThisComputer(httpx.AsyncHTTPTransport):
    """A real connection. Only this class still has one: conftest.py refuses all others."""

    handle_async_request = httpx.AsyncHTTPTransport.handle_async_request


FIRST_PIECE = b'data: {"choices": [{"delta": {"content": "Hel"}}]}\n\n'


@pytest.mark.parametrize("written", [b"", b"HTTP/1.1 200 OK\r\n\r\n" + FIRST_PIECE])
async def test_giving_up_closes_the_connection_so_the_provider_stops_writing(written):
    hung_up = asyncio.Event()

    async def fall_silent(reader, writer):
        writer.write(written)
        await reader.read()  # until the other side hangs up
        hung_up.set()
        writer.close()

    async with await asyncio.start_server(fall_silent, "127.0.0.1", 0) as server:
        provider = OpenAIProvider("sk-pretend-openai-key")
        await provider.close()
        port = server.sockets[0].getsockname()[1]
        provider.client = httpx.AsyncClient(
            transport=_ToThisComputer(), base_url=f"http://127.0.0.1:{port}", timeout=None
        )
        with pytest.raises(ProviderError, match="timeout") as silent:
            await provider.chat("gpt-6-luna", HI, timeouts=ReplyTimeouts(first_words=0.5, silence=0.1))
        assert (silent.value.kind, silent.value.words_received) == ("silent", "Hel" if written else "")
        await asyncio.wait_for(hung_up.wait(), timeout=5)
        await provider.close()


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


def test_a_request_with_all_its_tries_takes_less_than_five_minutes():
    """An app's cap on requests at once counts a request that has started for no longer than that."""
    assert 3 * ReplyTimeouts().total + RETRY_AFTER_SECONDS < 5 * 60
