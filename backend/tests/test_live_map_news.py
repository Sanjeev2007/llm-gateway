"""Task 92: what's new since the open Live map last asked: the requests that ended, which apps are blocked now and each
provider's state."""
import asyncio
from collections import Counter
from datetime import timedelta

import pytest
from sqlalchemy import text

from app.core.errors import budget_reasons
from app.services import live_map_news, next_try
from app.services.providers.base import ProviderChunk, ProviderError
from app.services.providers.northwind import NorthwindProvider
from app.services.role_check import BY_ITSELF
from tests.helpers import (
    FakeProvider,
    TakesTurns,
    add_budget,
    add_request,
    add_unusable_key,
    answers_with,
    mark_down,
    queries_of,
    query_rows,
    refusal_of,
    run_sql,
    running_gateway,
    send,
    sign_up,
    spend_all,
    viewer_of,
)


class Slow(FakeProvider):
    """Answers once it's let go."""

    def __init__(self) -> None:
        super().__init__(ProviderChunk(text="ok"), ProviderChunk(tokens_in=1, tokens_out=1))
        self.go = asyncio.Event()

    async def stream_chat(self, model, messages, max_tokens: int = 500):
        self.called = True
        await self.go.wait()
        async for chunk in super().stream_chat(model, messages, max_tokens):
            yield chunk


ANSWERS = answers_with(1, 1)
FAILS = FakeProvider(error=ProviderError("no", kind="too_fast"))  # not tried again


@pytest.fixture
async def admin(engine, app_key, monkeypatch):
    """Raj's browser. He's the admin. There's one app, "Survey chat" (1), with a budget at Northwind AI and OpenAI.
    Every provider answers, until a test puts another one in its place."""
    monkeypatch.setattr(next_try, "RETRY_AFTER_SECONDS", 0)
    async with running_gateway(providers={name: ANSWERS for name in ("openai", "anthropic", "northwind")}) as running:
        await sign_up(running)
        await add_budget(engine, "openai")
        yield running


class OpenMap:
    """An open Live map: it asks what's new since its last question."""

    def __init__(self, browser, **picked) -> None:
        self.browser = browser
        self.picked = picked
        self.since = {}

    async def ask(self) -> dict:
        answer = await self.browser.get("/api/live-map/news", params=self.picked | self.since)
        assert answer.status_code == 200, answer.text
        news = answer.json()
        self.since = {"after": news["last"], "awaited": news["awaited"]}
        return news

    async def new(self) -> list[dict]:
        return (await self.ask())["requests"]


async def _open(browser, **picked) -> OpenMap:
    opened = OpenMap(browser, **picked)
    await opened.ask()
    return opened


async def _sent(browser, key, **extra) -> str:
    """Sends a request, and gives its code."""
    return (await send(browser, key, **extra)).json()["id"]


async def _started(slow, *requests):
    """Sends these, and waits until the slow provider has the first."""
    running = [asyncio.create_task(request) for request in requests]
    while not slow.called:
        await asyncio.sleep(0.01)
    return running


async def test_to_the_first_question_no_request_is_new(admin, app_key):
    await send(admin, app_key)

    first = await OpenMap(admin).ask()

    assert (first["last"], first["awaited"], first["requests"]) == (1, [], [])
    assert set(first) == set(await (await _open(admin)).ask())


async def test_a_new_request_is_told_once(admin, app_key):
    opened = await _open(admin)
    assert await opened.new() == []

    code = await _sent(admin, app_key)

    assert await opened.new() == [{"code": code, "app_id": 1, "providers": ["northwind"], "status": "done"}]
    assert await opened.new() == []


async def test_a_request_that_ends_after_one_with_a_higher_id_isnt_missed(admin, app_key):
    opened = await _open(admin)
    slow = admin.app.state.providers["northwind"] = Slow()
    (running,) = await _started(slow, _sent(admin, app_key))
    assert await opened.new() == []  # it's drawn when it's over

    quick = await _sent(admin, app_key, model="gpt-6-luna")
    assert [new["code"] for new in await opened.new()] == [quick]
    assert await opened.new() == []

    slow.go.set()
    code = await running
    assert [new["code"] for new in await opened.new()] == [code]
    assert await opened.new() == []


async def test_a_request_that_ran_when_the_map_was_opened_is_told_when_its_over(admin, app_key):
    slow = admin.app.state.providers["northwind"] = Slow()
    (running,) = await _started(slow, _sent(admin, app_key))
    opened = await _open(admin)

    slow.go.set()
    code = await running

    assert [new["code"] for new in await opened.new()] == [code]


async def test_a_request_thats_still_being_saved_behind_a_higher_id_isnt_missed(admin, app_key, engine):
    opened = await _open(admin)
    key_id = await add_unusable_key(engine, 1, cancelled=True)
    save = text(
        "INSERT INTO requests (request_code, gateway_key_id, status, prompt) VALUES ('behind', :k, 'refused', 'Hi')"
    )
    async with engine.connect() as saving:
        await saving.execute(save, {"k": key_id})  # it has its ID, and nobody else sees it yet
        ahead = await _sent(admin, app_key)
        assert [new["code"] for new in await opened.new()] == [ahead]
        await saving.commit()

    assert [new["code"] for new in await opened.new()] == ["behind"]
    assert await opened.new() == []


async def test_each_of_many_requests_at_once_is_told_exactly_once(admin, app_key, monkeypatch):
    monkeypatch.setattr(live_map_news, "SHOWN", 1000)
    opened = await _open(admin)
    told = []

    async def send_some():
        return [await _sent(admin, app_key) for _ in range(8)]

    sending = asyncio.gather(*(send_some() for _ in range(5)))
    while not sending.done():
        told += await opened.new()
    told += await opened.new()

    sent = [code for codes in await sending for code in codes]
    assert Counter(new["code"] for new in told) == Counter(sent)


async def test_a_switch_names_both_providers_in_order(admin, app_key):
    opened = await _open(admin)
    admin.app.state.providers["northwind"] = FAILS

    await send(admin, app_key)

    (new,) = await opened.new()
    assert (new["providers"], new["status"]) == (["northwind", "openai"], "done")


async def test_a_provider_thats_tried_again_is_named_once(admin, app_key):
    opened = await _open(admin)
    hiccup = FakeProvider(error=ProviderError("no"))
    admin.app.state.providers["northwind"] = TakesTurns(hiccup, ANSWERS, hiccup, hiccup)

    await send(admin, app_key)
    await send(admin, app_key)

    assert [new["providers"] for new in await opened.new()] == [["northwind"], ["northwind", "openai"]]


async def test_a_request_that_fails_everywhere_and_a_refused_one(admin, app_key, engine):
    opened = await _open(admin)
    admin.app.state.providers |= {"northwind": FAILS, "openai": FAILS}
    await send(admin, app_key)
    await spend_all(engine, "northwind")
    await send(admin, app_key)

    failed, refused = await opened.new()

    assert (failed["providers"], failed["status"]) == (["northwind", "openai"], "failed")
    assert (refused["app_id"], refused["providers"], refused["status"]) == (1, [], "refused")


async def test_a_made_up_key_has_no_app(admin):
    opened = await _open(admin)

    await send(admin, "made-up")

    (new,) = await opened.new()
    assert (new["app_id"], new["providers"], new["status"]) == (None, [], "refused")


async def test_of_many_only_the_5_newest_are_told_the_oldest_first(admin, app_key):
    opened = await _open(admin)
    sent = [await _sent(admin, app_key) for _ in range(7)]

    assert [new["code"] for new in await opened.new()] == sent[-5:]
    assert await opened.new() == []


async def test_with_a_provider_only_what_went_there(admin, app_key, engine):
    opened = await _open(admin, provider="openai")
    await send(admin, app_key)
    asked_there = await _sent(admin, app_key, model="gpt-6-luna")
    admin.app.state.providers["northwind"] = FAILS
    switched = await _sent(admin, app_key)
    await spend_all(engine, "openai")
    await send(admin, app_key, model="gpt-6-luna")

    news = await opened.ask()

    assert [new["code"] for new in news["requests"]] == [asked_there, switched]
    assert news["blocked"] == [{"app_id": 1, "reason": budget_reasons("openai")[0]}]


async def test_says_which_apps_are_blocked_and_each_providers_state_as_the_map_does(admin, app_key, engine):
    admin.app.state.providers["northwind"] = NorthwindProvider()  # the map shows its mode
    opened = await _open(admin)
    news = await opened.ask()
    assert news["blocked"] == []
    assert news["providers"] == {"openai": "up", "anthropic": "up", "northwind": "up"}

    await mark_down(admin, "anthropic")
    await spend_all(engine, "northwind")
    await send(admin, app_key)

    news = await opened.ask()
    shown = (await admin.get("/api/live-map")).json()
    assert news["providers"] == {provider["name"]: provider["state"] for provider in shown["providers"]}
    assert news["providers"]["anthropic"] == "down"
    assert news["blocked"] == [{"app_id": 1, "reason": shown["apps"][0]["blocked"]}]
    assert news["blocked"][0]["reason"] in budget_reasons("northwind")


async def test_asking_isnt_using_the_dashboard_and_viewers_may_ask(admin, engine):
    last_used = "SELECT last_used_at FROM logins ORDER BY id"
    async with viewer_of(admin, engine) as viewer:
        before = await query_rows(engine, last_used)
        clock = admin.app.state.clock
        start = clock.now()

        clock.now = lambda: start + timedelta(hours=20)
        await _open(viewer)
        assert await query_rows(engine, last_used) == before

        clock.now = lambda: start + timedelta(hours=25)
        assert refusal_of(await viewer.get("/api/live-map/news"))[:2] == (401, "logged_out")


@pytest.mark.parametrize("picks_every", [None, 20])
async def test_an_open_map_alone_doesnt_keep_a_login_but_a_pick_does(admin, picks_every):
    """60 hours of an open map, which reads its numbers again by itself every hour. `picks_every`: hours."""
    admin.app.state.providers["northwind"] = NorthwindProvider()  # the map shows its mode
    clock = admin.app.state.clock
    start = clock.now()
    clock.now = lambda: start
    assert (await admin.get("/api/live-map")).status_code == 200
    lasted = 0
    for hour in range(1, 61):
        clock.now = lambda hour=hour: start + timedelta(hours=hour)
        by_itself = {} if picks_every and hour % picks_every == 0 else {BY_ITSELF: "1"}
        answers = [await admin.get(path, headers=by_itself) for path in ("/api/live-map", "/api/apps")]
        answers.append(await admin.get("/api/live-map/news"))
        if {answer.status_code for answer in answers} != {200}:
            assert [refusal_of(answer)[:2] for answer in answers] == [(401, "logged_out")] * 3
            break
        lasted = hour
    assert lasted == (60 if picks_every else 24)


@pytest.mark.parametrize("asked", ["after=-1", "after=x", "after=1&awaited=0", "awaited=9999999999", "provider=x"])
async def test_a_wrong_address_is_refused(admin, asked):
    assert (await admin.get(f"/api/live-map/news?{asked}")).status_code == 400


async def test_the_awaited_ones_always_fit_in_an_address(admin, engine):
    key_id = await add_unusable_key(engine, 1, cancelled=True)
    many = (
        "INSERT INTO requests (request_code, gateway_key_id, status, prompt)"
        " SELECT gen_random_uuid()::text, :k, 'started', 'Hi' FROM generate_series(1, 2000) RETURNING id"
    )
    await run_sql(engine, many, k=key_id)
    await run_sql(engine, "SELECT setval(pg_get_serial_sequence('requests', 'id'), 1000000)")
    await run_sql(engine, many, k=key_id)

    news = await OpenMap(admin).ask()

    assert len(news["awaited"]) == live_map_news.MOST_RUNNING
    assert max(news["awaited"]) == news["last"]


async def test_takes_as_many_queries_for_many_requests_as_for_none(admin, engine):
    opened = await _open(admin)
    few = await queries_of(admin, lambda _: opened.ask())
    key_id = await add_unusable_key(engine, 1, cancelled=True)
    for _ in range(5):
        await add_request(engine, key_id, admin.app.state.clock.now())

    assert len(await queries_of(admin, lambda _: opened.ask())) == len(few)
