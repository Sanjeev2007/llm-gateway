"""Task 71: a provider that keeps silent is given up on, and the backup answers (US-12)."""
import asyncio

import httpx
import pytest

from app.core.settings import ReplyTimeouts, SettingsError, load_settings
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
    """Keeps sending pieces without any words in them."""

    async def stream_chat(self, model, messages, max_tokens=500):
        while True:
            yield ProviderChunk(text="")
            await asyncio.sleep(0.01)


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
    [(took,)] = await query_rows(
        engine, "SELECT extract(epoch FROM ended_at - created_at)::float FROM request_attempts WHERE is_failed"
    )
    assert 0.3 <= took < 2


class _ToThisComputer(httpx.AsyncHTTPTransport):
    """A real connection. Only this class still has one: conftest.py refuses all others."""

    handle_async_request = httpx.AsyncHTTPTransport.handle_async_request


async def test_giving_up_closes_the_connection_so_the_provider_stops_writing():
    hung_up = asyncio.Event()

    async def never_answer(reader, writer):
        await reader.read()  # until the other side hangs up
        hung_up.set()
        writer.close()

    async with await asyncio.start_server(never_answer, "127.0.0.1", 0) as server:
        provider = OpenAIProvider("sk-pretend-openai-key")
        await provider.close()
        port = server.sockets[0].getsockname()[1]
        provider.client = httpx.AsyncClient(
            transport=_ToThisComputer(), base_url=f"http://127.0.0.1:{port}", timeout=None
        )
        with pytest.raises(ProviderError, match="timeout") as silent:
            await provider.chat("gpt-6-luna", HI, timeouts=ReplyTimeouts(first_words=0.1))
        assert silent.value.kind == "silent"
        await asyncio.wait_for(hung_up.wait(), timeout=5)
        await provider.close()


def test_the_timeouts_come_from_the_settings_file(tmp_path):
    changed = load_settings(write_settings_file(tmp_path, reply_timeouts={"first_words": 2.5}))
    assert changed.reply_timeouts == ReplyTimeouts(first_words=2.5)


def test_an_older_settings_file_has_the_usual_timeouts(tmp_path):
    assert load_settings(write_settings_file(tmp_path, reply_timeouts=None)).reply_timeouts == ReplyTimeouts()
    assert ReplyTimeouts().first_words == 10


@pytest.mark.parametrize(
    "wrong", [{"first_words": 0}, {"first_words": "10"}, {"first_words": True}, {"first_word": 10}, 10]
)
def test_a_timeout_that_makes_no_sense_stops_the_start(tmp_path, wrong):
    with pytest.raises(SettingsError, match="reply_timeouts"):
        load_settings(write_settings_file(tmp_path, reply_timeouts=wrong))
