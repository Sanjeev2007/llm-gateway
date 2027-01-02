"""An app that asks for streaming gets its reply in pieces, as it's written."""
import asyncio
from contextlib import asynccontextmanager
import gc
import json
import socket
import time

import pytest
import uvicorn

from app.core.key_cleaning import KeyCleaner
from app.core.settings import ReplyTimeouts
from app.main import create_app
from app.services import gateway, streaming
from app.services.providers.base import Listener, ProviderChunk, ProviderError
from app.services.providers.northwind import NorthwindProvider
from tests.helpers import (
    NORTHWIND_PRICE,
    FakeProvider,
    TakesTurns,
    add_budget,
    answers_with,
    failures,
    make_settings,
    query_rows,
    refusal_of,
    run_sql,
    running_gateway,
    send,
    spend_all,
)
from tests.test_next_try import (
    assert_nothing_is_held_and_spent_is_what_the_tries_cost,
    fails,
    only_request,
    tries_of,
)

HELLO_THERE = [
    ProviderChunk(text="Hello"),
    ProviderChunk(text=" there"),
    ProviderChunk(tokens_in=11, tokens_out=3, finish_reason="stop"),
]
PRETEND_KEY = "sk-pretend-openai-key"


@pytest.fixture
async def key(engine, app_key):
    """The seeded app, with a budget at Northwind's backup too."""
    await add_budget(engine, "openai")
    return app_key


def events_in(body: str) -> list:
    """Each event of a streamed answer, as an app reads it."""
    events = body.split("\n\n")
    assert events.pop() == ""
    assert all(event.startswith("data: ") for event in events)
    texts = [event.removeprefix("data: ") for event in events]
    return [text if text == "[DONE]" else json.loads(text) for text in texts]


def words_in(events: list) -> str:
    pieces = [event for event in events if event != "[DONE]" and event.get("choices")]
    return "".join(piece["choices"][0]["delta"].get("content", "") for piece in pieces)


class ThenWaits(FakeProvider):
    """Sends its pieces, then nothing more. Says when it has, and when the gateway gave up on it."""

    def __init__(self, *chunks: ProviderChunk) -> None:
        super().__init__(*chunks)
        self.waits = asyncio.Event()
        self.stopped = asyncio.Event()

    async def stream_chat(self, model, messages, max_tokens=500):
        try:
            async for chunk in super().stream_chat(model, messages, max_tokens):
                yield chunk
            self.waits.set()
            await asyncio.Event().wait()
        finally:
            self.stopped.set()


class App:
    """An app on a real connection, which can read piece by piece and hang up."""

    def __init__(self, reader, writer) -> None:
        self.reader = reader
        self.writer = writer

    async def next_event(self) -> str:
        """Up to the end of the next event. What HTTP puts around it stays in."""
        return (await self.reader.readuntil(b"\n\n")).decode()

    async def hang_up(self) -> None:
        self.writer.close()
        await self.writer.wait_closed()


@asynccontextmanager
async def gateway_on_a_port(settings=None, **providers):
    """A real server, because only that one notices a hang-up. Gives a way to ask it, and the server."""
    app = create_app(settings or make_settings(), providers=providers)
    server = uvicorn.Server(uvicorn.Config(app, port=0, log_config=None, timeout_graceful_shutdown=1))
    serving = asyncio.create_task(server.serve())
    async with asyncio.timeout(30):
        while not server.started:
            await asyncio.sleep(0.01)

        async def ask(key: str) -> App:
            port = server.servers[0].sockets[0].getsockname()[1]
            reader, writer = await asyncio.open_connection("127.0.0.1", port)
            messages = [{"role": "user", "content": "Hi"}]
            body = json.dumps({"model": "northwind-1", "messages": messages, "stream": True})
            writer.write(
                f"POST /v1/chat/completions HTTP/1.1\r\nHost: test\r\nAuthorization: Bearer {key}\r\n"
                f"Content-Length: {len(body)}\r\n\r\n{body}".encode()
            )
            return App(reader, writer)

        try:
            yield ask, server
        finally:
            server.should_exit = True
            await serving


async def until_it_ended(engine) -> tuple:
    async with asyncio.timeout(10):
        while (request := await only_request(engine))[0] == "started":
            await asyncio.sleep(0.01)
    return request


# --- The format ---


async def test_the_pieces_are_in_openais_format_and_together_are_the_saved_reply(engine, app_key):
    async with running_gateway(providers={"northwind": FakeProvider(*HELLO_THERE)}) as client:
        answer = await send(client, app_key, stream=True)

    assert (answer.status_code, answer.headers["content-type"]) == (200, "text/event-stream; charset=utf-8")
    *pieces, done = events_in(answer.text)
    assert done == "[DONE]"
    [(code, sent_at)] = await query_rows(engine, "SELECT request_code, created_at FROM requests")
    for piece in pieces:
        assert piece.keys() == {"id", "object", "created", "model", "choices"}
        assert (piece["id"], piece["object"], piece["model"]) == (code, "chat.completion.chunk", "northwind-1")
        assert piece["created"] == int(sent_at.timestamp())
    assert [piece["choices"] for piece in pieces] == [
        [{"index": 0, "delta": {"role": "assistant", "content": ""}, "finish_reason": None}],
        [{"index": 0, "delta": {"content": "Hello"}, "finish_reason": None}],
        [{"index": 0, "delta": {"content": " there"}, "finish_reason": None}],
        [{"index": 0, "delta": {}, "finish_reason": "stop"}],
    ]
    assert await only_request(engine) == ("done", None, "Hello there")
    assert await tries_of(engine) == [("northwind", None, NORTHWIND_PRICE.cost(11, 3))]
    await assert_nothing_is_held_and_spent_is_what_the_tries_cost(engine)
    checks = await query_rows(engine, "SELECT name::text, is_passed FROM request_checks ORDER BY id")
    assert checks == [("key", True), ("limits", True), ("reserve", True), ("settle", True)]


async def test_the_tokens_come_last_if_the_app_asks_for_them(app_key):
    async with running_gateway(providers={"northwind": FakeProvider(*HELLO_THERE)}) as client:
        answer = await send(client, app_key, stream=True, stream_options={"include_usage": True})

    *pieces, usage, done = events_in(answer.text)
    assert (usage["choices"], done) == ([], "[DONE]")
    assert usage["usage"] == {"prompt_tokens": 11, "completion_tokens": 3, "total_tokens": 14}
    assert [piece["usage"] for piece in pieces] == [None] * 4


async def test_a_reply_without_a_single_word_is_still_a_complete_one(engine, app_key):
    nothing = FakeProvider(ProviderChunk(tokens_in=11, tokens_out=0, finish_reason="content_filter"))
    async with running_gateway(providers={"northwind": nothing}) as client:
        answer = await send(client, app_key, stream=True)

    _, end, done = events_in(answer.text)
    assert (end["choices"][0]["finish_reason"], done) == ("content_filter", "[DONE]")
    assert await only_request(engine) == ("done", None, "")


async def test_no_character_of_a_reply_can_break_its_event(app_key):
    odd = "a\n\nb\u2028c \u00e4 \U0001f600"
    async with running_gateway(providers={"northwind": FakeProvider(ProviderChunk(text=odd))}) as client:
        answer = await send(client, app_key, stream=True)

    assert words_in(events_in(answer.text)) == odd
    assert answer.text.isascii()


@pytest.mark.parametrize(
    ("asked", "wrong"),
    [
        ({"stream": "yes"}, "stream must be true or false"),
        ({"stream": True, "stream_options": True}, "stream_options must be an object"),
        (
            {"stream": True, "stream_options": {"include_usage": "false"}},
            "stream_options.include_usage must be true or false",
        ),
    ],
)
async def test_a_wish_for_streaming_that_makes_no_sense_is_refused(app_key, asked, wrong):
    async with running_gateway() as client:
        answer = await send(client, app_key, **asked)
    assert refusal_of(answer) == (400, "bad_request", f"bad request: {wrong}")


# --- Until the first word ---


async def test_each_word_reaches_the_app_before_the_next_one_is_written(key):
    northwind = ThenWaits(ProviderChunk(text="Hello"))
    async with gateway_on_a_port(northwind=northwind) as (ask, _):
        app = await ask(key)
        role, hello = await app.next_event(), await app.next_event()
        assert ('"role": "assistant"' in role, '"content": "Hello"' in hello) == (True, True)
        await app.hang_up()


async def test_before_the_first_word_the_retry_and_the_backup_work_as_usual(engine, key):
    providers = {"northwind": fails(), "openai": FakeProvider(*HELLO_THERE)}
    async with running_gateway(providers=providers) as client:
        answer = await send(client, key, stream=True)

    events = events_in(answer.text)
    assert (words_in(events), events[0]["model"], events[-1]) == ("Hello there", "gpt-6-luna", "[DONE]")
    assert [(provider, kind) for provider, kind, _ in await tries_of(engine)] == [
        ("northwind", "hiccup"), ("northwind", "hiccup"), ("openai", None),
    ]
    await assert_nothing_is_held_and_spent_is_what_the_tries_cost(engine)


async def test_before_the_first_word_an_error_is_a_normal_one_with_its_number(engine, key):
    async with running_gateway(providers={"northwind": fails("silent"), "openai": fails("silent")}) as client:
        both_failed = await send(client, key, stream=True)
        await run_sql(engine, "UPDATE apps SET max_requests_per_minute = 1")
        too_many = await send(client, key, stream=True)
        await run_sql(engine, "UPDATE apps SET max_requests_per_minute = 60")
        await spend_all(engine, "northwind")
        no_money = await send(client, key, stream=True)

    assert refusal_of(both_failed) == (502, "provider_failed", "provider failed")
    [(code,)] = await query_rows(engine, "SELECT request_code FROM requests WHERE status = 'failed'")
    assert both_failed.json()["error"]["request_id"] == code
    assert (too_many.status_code, no_money.status_code) == (429, 402)


# --- After it ---


@pytest.mark.parametrize("kind", ["hiccup", "silent", "too_fast"])
async def test_a_reply_that_breaks_off_ends_with_an_error_and_no_done(engine, key, kind):
    northwind = TakesTurns(fails(kind, ProviderChunk(text="Hello"), ProviderChunk(text=" th")))  # no second try
    openai = answers_with(1, 1)
    async with running_gateway(providers={"northwind": northwind, "openai": openai}) as client:
        answer = await send(client, key, stream=True)

    *pieces, error = events_in(answer.text)
    [(code,)] = await query_rows(engine, "SELECT request_code FROM requests")
    assert (answer.status_code, words_in(pieces)) == (200, "Hello th")
    assert error == {"error": {"type": "provider_failed", "message": "provider failed", "request_id": code}}
    assert openai.called is False
    assert await only_request(engine) == ("failed", "provider failed", "Hello th")
    assert await tries_of(engine) == [("northwind", kind, NORTHWIND_PRICE.cost(1, 2))]  # 4 characters a token
    await assert_nothing_is_held_and_spent_is_what_the_tries_cost(engine)


async def test_northwind_stopping_halfway_streams_its_half(engine, key):
    northwind = NorthwindProvider()
    northwind.mode = "stops_halfway"
    settings = make_settings(reply_timeouts=ReplyTimeouts(silence=0.2))
    async with running_gateway(settings, providers={"northwind": northwind, "openai": answers_with(1, 1)}) as client:
        answer = await send(client, key, stream=True)

    *pieces, error = events_in(answer.text)
    assert (words_in(pieces), error["error"]["message"]) == ("Northwind AI", "provider failed")
    assert await failures(engine) == [("silent", "no new words for 0.2 seconds (timeout)")]


# --- The app hangs up ---


async def test_a_hang_up_halfway_stops_the_provider_and_saves_and_charges_what_was_written(
    engine, key, monkeypatch, caplog
):
    monkeypatch.setattr(gateway.log, "disabled", False)  # Alembic, which made the test tables, turned it off
    northwind, openai = ThenWaits(ProviderChunk(text="Hello"), ProviderChunk(text=" there")), answers_with(1, 1)
    async with gateway_on_a_port(northwind=northwind, openai=openai) as (ask, _):
        app = await ask(key)
        await app.next_event()
        await app.next_event()
        await app.hang_up()
        assert await until_it_ended(engine) == ("failed", "the app hung up", "Hello there")
        assert northwind.stopped.is_set()

    assert openai.called is False
    assert await tries_of(engine) == [("northwind", None, NORTHWIND_PRICE.cost(1, 3))]
    assert await failures(engine) == [(None, "the app hung up")]
    assert "northwind was cut off (1 tokens in and 3 out): the app hung up" in caplog.text
    await assert_nothing_is_held_and_spent_is_what_the_tries_cost(engine)


# Anthropic tells the tokens in before it writes. They're paid for even if nobody waits for the words.
@pytest.mark.parametrize(("told", "cost"), [([], 0), ([ProviderChunk(tokens_in=9)], NORTHWIND_PRICE.cost(9, 0))])
async def test_a_hang_up_before_the_first_word_costs_what_was_told_and_asks_nobody_else(engine, key, told, cost):
    northwind, openai = ThenWaits(*told), answers_with(1, 1)
    async with gateway_on_a_port(northwind=northwind, openai=openai) as (ask, _):
        app = await ask(key)
        await northwind.waits.wait()
        await app.hang_up()
        assert await until_it_ended(engine) == ("failed", "the app hung up", None)
        assert northwind.stopped.is_set()

    assert openai.called is False
    assert await tries_of(engine) == [("northwind", None, cost)]
    await assert_nothing_is_held_and_spent_is_what_the_tries_cost(engine)


async def test_a_provider_that_fails_before_the_first_word_is_free_whatever_it_told(engine, key):
    northwind = FakeProvider(ProviderChunk(tokens_in=9), error=ProviderError("429", "too_fast"))
    async with running_gateway(providers={"northwind": northwind, "openai": answers_with(1, 1)}) as client:
        await send(client, key, stream=True)

    assert (await tries_of(engine))[0] == ("northwind", "too_fast", 0)


@pytest.mark.parametrize("stream", [False, True])
async def test_a_first_word_that_could_begin_a_key_is_paid_for_but_not_shown(engine, app_key, monkeypatch, stream):
    monkeypatch.setenv("OPENAI_API_KEY", PRETEND_KEY)
    northwind = FakeProvider(ProviderChunk(text="sk-"), error=ProviderError("400", "written_wrong"))
    async with running_gateway(providers={"northwind": northwind}) as client:
        await send(client, app_key, stream=stream)

    assert await tries_of(engine) == [("northwind", "written_wrong", NORTHWIND_PRICE.cost(1, 1))]
    assert (await only_request(engine))[2] is None


async def test_only_the_first_ending_counts():
    listener = Listener()
    with pytest.raises(ProviderError, match="the app hung up"):
        async with listener.until_it_hangs_up():
            listener.hang_up("the app hung up")
            try:
                await asyncio.Event().wait()
            finally:  # a provider's connection takes a moment to close, and the gateway is stopped just then
                listener.hang_up("the gateway was stopped")


async def test_a_hang_up_between_two_tries_calls_no_provider_any_more(engine, key, monkeypatch):
    monkeypatch.setattr("app.services.next_try.RETRY_AFTER_SECONDS", 0.5)
    northwind = TakesTurns(fails(), ThenWaits(ProviderChunk(text="Hello")))
    async with gateway_on_a_port(northwind=northwind) as (ask, _):
        app = await ask(key)
        while not northwind.calls:
            await asyncio.sleep(0.01)
        await app.hang_up()
        assert await until_it_ended(engine) == ("failed", "the app hung up", None)

    assert (northwind.calls, await tries_of(engine)) == (1, [("northwind", "hiccup", 0)])
    await assert_nothing_is_held_and_spent_is_what_the_tries_cost(engine)


async def test_a_hang_up_after_the_replys_end_changes_nothing(engine, key):
    northwind = ThenWaits(*HELLO_THERE, ProviderChunk(is_last=True))  # its connection stays open
    async with gateway_on_a_port(northwind=northwind) as (ask, _):
        app = await ask(key)
        await northwind.waits.wait()
        await app.hang_up()
        assert await until_it_ended(engine) == ("done", None, "Hello there")

    assert await tries_of(engine) == [("northwind", None, NORTHWIND_PRICE.cost(11, 3))]


async def test_a_gateway_that_is_stopped_saves_the_streams_it_cuts_off(engine, key):
    northwind = ThenWaits(ProviderChunk(text="Hello"))
    async with gateway_on_a_port(northwind=northwind) as (ask, _):
        app = await ask(key)
        await northwind.waits.wait()

    rest = (await app.reader.read()).decode()
    [(code,)] = await query_rows(engine, "SELECT request_code FROM requests")
    told = {"type": "cut_off", "message": "the gateway was stopped", "request_id": code}
    assert "Hello" in rest and json.dumps({"error": told}) in rest and "[DONE]" not in rest
    assert await only_request(engine) == ("failed", "the gateway was stopped", "Hello")
    await assert_nothing_is_held_and_spent_is_what_the_tries_cost(engine)


@pytest.mark.parametrize("words", [[ProviderChunk(text="Hello")], []])
async def test_a_bug_after_the_reply_still_ends_with_an_error_and_is_logged(engine, app_key, monkeypatch, caplog, words):
    async def broken(*args, **kwargs):
        raise RuntimeError("a bug")

    monkeypatch.setattr(gateway, "finish_attempt", broken)
    monkeypatch.setattr(streaming.log, "disabled", False)
    async with running_gateway(providers={"northwind": FakeProvider(*words)}) as client:
        answer = await send(client, app_key, stream=True)

    [(code,)] = await query_rows(engine, "SELECT request_code FROM requests")
    told = {"type": "internal_error", "message": "something went wrong in the gateway", "request_id": code}
    if words:
        assert (events_in(answer.text)[-1], words_in(events_in(answer.text)[:-1])) == ({"error": told}, "Hello")
    else:
        assert (answer.status_code, answer.json()) == (500, {"error": told})
    [record] = [record for record in caplog.records if code in record.message]
    assert str(record.exc_info[1]) == "a bug"


async def test_a_gateway_only_stops_once_the_streams_it_cut_off_are_saved(engine, key, monkeypatch):
    save_reply = gateway._save_reply

    async def save_slowly(*args) -> None:
        await asyncio.sleep(1.5)  # longer than the server gives to what still runs
        await save_reply(*args)

    monkeypatch.setattr(gateway, "_save_reply", save_slowly)
    northwind = FakeProvider(ProviderChunk(text="Hello"), ProviderChunk(is_last=True))
    async with gateway_on_a_port(northwind=northwind) as (ask, _):
        app = await ask(key)
        await app.reader.readuntil(b"Hello")

    assert await only_request(engine) == ("done", None, "Hello")


async def test_a_gateway_that_is_stopped_before_the_first_word_answers_with_an_error(engine, key):
    northwind = ThenWaits()
    async with gateway_on_a_port(northwind=northwind) as (ask, _):
        app = await ask(key)
        await northwind.waits.wait()

    answer = (await app.reader.read()).decode()
    assert answer.startswith("HTTP/1.1 503") and "the gateway was stopped" in answer
    assert await only_request(engine) == ("failed", "the gateway was stopped", None)
    await assert_nothing_is_held_and_spent_is_what_the_tries_cost(engine)


# --- Slow apps, slow providers, many at once ---


async def ask_with(client, key, send_to_the_app) -> None:
    """Ask as an app would whose connection takes each part of the answer like this."""
    body = json.dumps({"model": "northwind-1", "messages": [{"role": "user", "content": "Hi"}], "stream": True})
    asked = False

    async def receive():
        nonlocal asked
        if asked:
            await asyncio.Event().wait()
        asked = True
        return {"type": "http.request", "body": body.encode(), "more_body": False}

    scope = {
        "type": "http", "method": "POST", "path": "/v1/chat/completions", "query_string": b"",
        "headers": [(b"authorization", f"Bearer {key}".encode())], "client": ("127.0.0.1", 1),
    }
    await client.app(scope, receive, send_to_the_app)


async def test_the_time_an_app_takes_to_read_is_not_the_providers(engine, app_key):
    taken = []

    async def slowly(message):
        await asyncio.sleep(0.15)
        taken.append(message.get("body", b"").decode())

    timeouts = ReplyTimeouts(first_words=0.3, silence=0.3, total=0.3)  # far less than it takes the app
    northwind = FakeProvider(*HELLO_THERE)
    async with running_gateway(make_settings(reply_timeouts=timeouts), providers={"northwind": northwind}) as client:
        await ask_with(client, app_key, slowly)

    assert events_in("".join(taken))[-1] == "[DONE]"
    assert await only_request(engine) == ("done", None, "Hello there")


async def test_an_app_that_stops_reading_keeps_only_its_connection(engine, app_key, monkeypatch):
    monkeypatch.setattr("app.services.streaming.SECONDS_TO_TAKE_A_PIECE", 0.3)
    piece = "x" * 3000  # so many that they don't fit in what waits between the two, also on Linux, which holds 4 MB
    async with gateway_on_a_port(northwind=FakeProvider(*[ProviderChunk(text=piece)] * 4000)) as (ask, server):
        app = await ask(app_key)
        await app.next_event()
        app.writer.transport.pause_reading()
        app.writer.get_extra_info("socket").setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 4096)
        # The provider wrote all of it, so it's saved and paid for.
        assert await until_it_ended(engine) == ("done", None, piece * 4000)

        assert server.server_state.tasks
        async with asyncio.timeout(5):
            while server.server_state.tasks:
                await asyncio.sleep(0.01)
        assert server.server_state.connections
        app.writer.transport.abort()


async def test_an_app_that_stops_reading_stops_the_provider_and_python_reports_no_error(engine, app_key, monkeypatch):
    monkeypatch.setattr("app.services.streaming.SECONDS_TO_TAKE_A_PIECE", 0.2)
    reported = []  # by Python, about errors that nobody read
    asyncio.get_running_loop().set_exception_handler(lambda _, context: reported.append(context["message"]))

    async def never(message):
        await asyncio.Event().wait()

    northwind = ThenWaits(ProviderChunk(text="Hello"))
    async with running_gateway(providers={"northwind": northwind}) as client:
        await ask_with(client, app_key, never)
        assert await until_it_ended(engine) == ("failed", "the app hung up", "Hello")

    assert northwind.stopped.is_set()
    gc.collect()
    assert reported == []


async def test_a_reply_that_never_pauses_still_ends_after_the_total(engine, app_key):
    class NeverPauses(FakeProvider):
        async def stream_chat(self, model, messages, max_tokens=500):
            for _ in range(1000):
                time.sleep(0.005)  # noqa: ASYNC251 - its next piece is there each time the gateway asks
                yield ProviderChunk(text="word ")

    settings = make_settings(reply_timeouts=ReplyTimeouts(total=0.2))
    async with running_gateway(settings, providers={"northwind": NeverPauses()}) as client:
        await send(client, app_key, stream=True)
    assert await failures(engine) == [("silent", "not finished after 0.2 seconds (timeout)")]


async def test_a_stream_counts_as_running_until_its_end_and_not_a_moment_longer(engine, app_key):
    await run_sql(engine, "UPDATE apps SET max_running_requests = 1")
    northwind = TakesTurns(ThenWaits(ProviderChunk(text="Hello")), FakeProvider(*HELLO_THERE), FakeProvider(*HELLO_THERE))
    async with gateway_on_a_port(northwind=northwind) as (ask, _):
        first = await ask(app_key)
        await first.next_event()
        second = await ask(app_key)
        assert b"429" in await second.reader.readline()

        await first.hang_up()
        while await query_rows(engine, "SELECT 1 FROM requests WHERE status = 'started'"):
            await asyncio.sleep(0.01)
        for _ in range(2):  # each right after the [DONE] of the one before it
            app = await ask(app_key)
            assert b"200" in await app.reader.readline()
            await app.reader.readuntil(b"[DONE]")


async def test_50_streams_at_once_hold_no_connection_to_the_database(engine, app_key):
    everyone, go_on = asyncio.Barrier(51), asyncio.Event()

    class AllTogether(FakeProvider):
        async def stream_chat(self, model, messages, max_tokens=500):
            yield ProviderChunk(text="Hello")
            await everyone.wait()
            await go_on.wait()
            yield ProviderChunk(text=" there", tokens_in=11, tokens_out=3)

    await run_sql(engine, "UPDATE apps SET max_running_requests = 50")
    async with running_gateway(providers={"northwind": AllTogether()}) as client:
        asking = [asyncio.create_task(send(client, app_key, stream=True)) for _ in range(50)]
        async with asyncio.timeout(20):
            await everyone.wait()
        assert client.app.state.engine.pool.checkedout() == 0
        go_on.set()
        answers = await asyncio.gather(*asking)

    assert {words_in(events_in(answer.text)) for answer in answers} == {"Hello there"}
    assert await query_rows(engine, "SELECT status::text, count(*) FROM requests GROUP BY status") == [("done", 50)]
    await assert_nothing_is_held_and_spent_is_what_the_tries_cost(engine)


# --- Real keys ---


@pytest.mark.parametrize("cut", range(1, len(PRETEND_KEY)))
def test_a_key_split_over_two_pieces_is_taken_out(monkeypatch, cut):
    monkeypatch.setenv("OPENAI_API_KEY", PRETEND_KEY)
    cleaner = KeyCleaner()
    told = [cleaner.clean(f"It is {PRETEND_KEY[:cut]}"), cleaner.clean(f"{PRETEND_KEY[cut:]} indeed"), cleaner.rest()]
    assert told == ["It is ", "[key removed] indeed", ""]


def test_words_flow_although_they_end_like_a_key_begins(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", PRETEND_KEY)
    cleaner = KeyCleaner()
    told = [cleaner.clean(piece) for piece in ("The", " doses", " and", " risk", "s")]
    assert told == ["The", " dose", "s and", " ri", "sk"]  # "sk" could begin it too, "sks" can't
    assert cleaner.rest() == "s"


async def test_a_key_never_reaches_the_app_or_the_log_not_even_half_of_it(engine, app_key, monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", PRETEND_KEY)
    a_whole_one = [ProviderChunk(text=piece) for piece in ("It is sk-pre", "tend-open", "ai-key", " indeed")]
    half_of_one = [ProviderChunk(text=piece) for piece in ("It is ", "sk-pretend-op")]
    northwind = TakesTurns(FakeProvider(*a_whole_one), FakeProvider(*half_of_one, error=ProviderError("500")))
    async with running_gateway(providers={"northwind": northwind}) as client:
        whole, half = [events_in((await send(client, app_key, stream=True)).text) for _ in range(2)]

    assert (words_in(whole), words_in(half)) == ("It is [key removed] indeed", "It is ")
    replies = await query_rows(engine, "SELECT reply FROM requests ORDER BY id")
    assert replies == [("It is [key removed] indeed",), ("It is ",)]
