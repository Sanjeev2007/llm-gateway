"""Task 66: one request's page: what was asked, what came back and what each attempt cost.
Task 80: its steps, in order. Task 177: the key it was sent with, in full."""
import asyncio
from contextlib import asynccontextmanager
from datetime import datetime, timedelta
from decimal import Decimal
import json

from cryptography.fernet import Fernet
import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from app.core.db import create_session_factory
from app.services.audit import add_audit_record
from app.services.crash_recovery import recover_crashed_requests
from app.services.providers.base import ProviderChunk, ProviderError
from tests.helpers import (
    AUDIT,
    FakeProvider,
    TakesTurns,
    add_budget,
    answers_with,
    make_settings,
    mark_down,
    post_chat,
    query_rows,
    refusal_of,
    run_sql,
    running_gateway,
    save_provider,
    send,
    sign_up,
    viewer_of,
)
from tests.test_budget_reserve import HoldingProvider
from tests.test_next_try import fails, leaves_no_money_for_a_retry, reserve_of
from tests.test_requests_page import SENT_AT, add_request, attempt, listed, prompt_for


@pytest.fixture
async def client(engine):
    async with running_gateway() as running:
        await sign_up(running)
        yield running


@pytest.fixture
async def demo_client(engine):
    async with running_gateway(make_settings(price_list="demo")) as running:
        await sign_up(running)
        yield running


async def opened(client, request_id):
    answer = await client.get(f"/api/requests/{request_id}")
    assert answer.status_code == 200, answer.text
    return answer.json()


async def sent_and_opened(client, key, **kwargs):
    """Send a request as this app and open its page."""
    await send(client, key, **kwargs)
    [row] = (await listed(client))["requests"]
    return await opened(client, row["request_id"])


def money(value):
    return None if value is None else Decimal(value)


async def test_a_finished_request_shows_what_was_asked_answered_and_charged(demo_client, app_key):
    page = await sent_and_opened(demo_client, app_key, content="How are you?")

    assert page["app"] == {"id": 1, "name": "Survey chat", "deleted": False}
    assert (page["key_start"], page["key_cancelled"]) == (f"{app_key[:7]}…", False)
    assert (page["status"], page["reason"], page["backup"], page["backup_reason"]) == ("done", None, False, None)
    assert page["messages"] == [{"role": "user", "content": "How are you?"}]
    assert page["prompt"] is None
    assert page["reply"] == "Northwind AI (northwind-1) received: How are you?"
    assert page["took_ms"] >= 0
    [only] = page["parts"]
    assert (only["provider"], only["model"], only["failed"], only["running"]) == ("northwind", "northwind-1", False, False)


async def test_input_and_output_add_up_to_the_requests_cost(demo_client, app_key):
    page = await sent_and_opened(demo_client, app_key, content="one two three")
    [only] = page["parts"]

    # 3 tokens in at $50 and 7 out at $200 per million for demo; $0.10 and $0.40 for real.
    assert (only["input"]["tokens"], only["output"]["tokens"], only["total"]["tokens"]) == (3, 7, 10)
    assert (money(only["input"]["demo"]), money(only["output"]["demo"])) == (Decimal("0.00015"), Decimal("0.0014"))
    assert (money(only["input"]["real"]), money(only["output"]["real"])) == (Decimal("0.0000003"), Decimal("0.0000028"))
    for list_name in ("demo", "real"):
        total = money(only["input"][list_name]) + money(only["output"][list_name])
        assert total == money(only["total"][list_name]) == money(page[f"{list_name}_cost"])


async def test_with_real_prices_there_is_no_demo_cost(client, app_key):
    page = await sent_and_opened(client, app_key)
    [only] = page["parts"]
    assert page["demo_cost"] is None
    assert [only[line]["demo"] for line in ("input", "output", "total")] == [None, None, None]


async def test_demo_prices_changed_since_give_no_split_and_keep_the_saved_total(client, engine):
    await add_request(engine, "a", attempt("northwind", demo_cost=Decimal("0.123")))
    [only] = (await opened(client, "a"))["parts"]
    assert (only["input"]["demo"], only["output"]["demo"], only["total"]["demo"]) == (None, None, "0.123")
    assert (only["input"]["tokens"], only["input"]["real"]) == (100, "0.00001")


async def test_a_model_since_removed_from_the_settings_gives_no_demo_split(client, engine):
    await add_request(engine, "a", attempt("northwind", model_name="northwind-0", demo_cost=Decimal("0.009")))
    [only] = (await opened(client, "a"))["parts"]
    assert (only["input"]["demo"], only["total"]["demo"], only["input"]["real"]) == (None, "0.009", "0.00001")


async def test_two_attempts_are_both_shown_and_add_up(client, engine):
    await add_request(
        engine,
        "a",
        attempt("openai", is_failed=True, error_message="500 server error", demo_cost=Decimal("0.01")),
        attempt(
            "anthropic",
            input_tokens=200,
            output_tokens=40,
            real_cost=Decimal("0.000036"),
            demo_cost=Decimal("0.02"),
        ),
        prompt=prompt_for("gpt-6-luna"),
    )
    page = await opened(client, "a")

    assert (page["backup"], page["backup_reason"]) == (True, "OpenAI failed")
    assert [entry["provider"] for entry in page["parts"]] == ["openai", "anthropic"]
    assert [entry["total"]["tokens"] for entry in page["parts"]] == [120, 240]
    for name in ("real", "demo"):
        assert sum(money(entry["total"][name]) for entry in page["parts"]) == money(page[f"{name}_cost"])


async def switch(engine, provider, action, when):
    async with create_session_factory(engine)() as session, session.begin():
        provider_id = await save_provider(session, provider)
        add_audit_record(session, done_by_id=1, action=action, ai_provider_id=provider_id, when=when)


@pytest.mark.parametrize(
    "records, reason",
    [
        ([("openai", "provider_marked_down", -60)], "OpenAI was marked down"),
        ([("openai", "provider_marked_up", -120), ("openai", "provider_marked_down", -60)], "OpenAI was marked down"),
        ([("openai", "provider_marked_down", -120), ("openai", "provider_marked_up", -60)], None),
        ([("openai", "provider_marked_down", -60), ("openai", "provider_marked_up", 60)], "OpenAI was marked down"),
        ([("openai", "provider_marked_down", 60)], None),
        # The gateway looks at the switch after the request has arrived (0 s), just before the try begins (2 s).
        ([("openai", "provider_marked_down", 1)], "OpenAI was marked down"),
        # Two switches at once: the one saved last counts, though its time is the earlier one.
        ([("openai", "provider_marked_up", -59), ("openai", "provider_marked_down", -60)], "OpenAI was marked down"),
        ([("openai", "provider_marked_down", -59), ("openai", "provider_marked_up", -60)], None),
        ([("anthropic", "provider_marked_down", -60)], None),
        ([], None),
    ],
)
async def test_a_backup_says_why_by_the_audit_of_when_it_was_sent(client, engine, records, reason):
    for provider, what, seconds in records:
        await switch(engine, provider, what, SENT_AT + timedelta(seconds=seconds))
    tried = attempt("anthropic", created_at=SENT_AT + timedelta(seconds=2))
    await add_request(engine, "a", tried, prompt=prompt_for("gpt-6-luna"))

    page = await opened(client, "a")

    assert (page["backup"], page["backup_reason"]) == (True, reason)
    assert [(entry["provider"], entry["model"]) for entry in page["parts"]] == [("anthropic", "claude-haiku-5-5")]


async def test_no_reason_for_a_backup_without_one(client, engine):
    await switch(engine, "openai", "provider_marked_down", SENT_AT - timedelta(seconds=1))
    await add_request(engine, "a", attempt("openai"), prompt=prompt_for("gpt-6-luna"))
    page = await opened(client, "a")
    assert (page["backup"], page["backup_reason"]) == (False, None)


async def test_a_refused_request_shows_its_reason_and_no_attempt(client, app_key):
    page = await sent_and_opened(client, app_key, model="gpt-6-luna")
    assert (page["status"], page["reason"]) == ("refused", "no budget for OpenAI")
    assert page["messages"] == [{"role": "user", "content": "Hi"}]
    assert (page["parts"], page["reply"], page["took_ms"]) == ([], None, None)
    assert (page["real_cost"], page["demo_cost"]) == (None, None)


async def test_a_failed_request_shows_its_reason_and_each_try(client, app_key):
    client.app.state.providers["northwind"].mode = "error"
    await mark_down(client, "openai")  # the backup
    page = await sent_and_opened(client, app_key)

    assert (page["status"], page["reason"], page["reply"]) == ("failed", "provider failed", None)
    first, retry = page["parts"]
    assert (first["provider"], first["model"], first["failed"], first["running"]) == ("northwind", None, True, False)
    assert (first["failure_kind"], first["error"]) == ("hiccup", "500 server error")
    assert first["total"] == {"tokens": 0, "real": "0.00", "demo": None}
    assert retry == first


async def test_a_running_request_has_no_tokens_or_cost_yet(client, engine):
    unfinished = attempt("northwind", ended_at=None, input_tokens=None, output_tokens=None, real_cost=None)
    await add_request(engine, "a", unfinished, status="started")

    page = await opened(client, "a")

    assert (page["status"], page["reply"], page["took_ms"], page["real_cost"]) == ("started", None, None, None)
    [only] = page["parts"]
    assert only["running"] is True
    nothing = {"tokens": None, "real": None, "demo": None}
    assert only["input"] == only["output"] == only["total"] == nothing


async def test_an_unknown_key_has_no_app_and_no_key(client, app_key):
    page = await sent_and_opened(client, "gw_made_up")
    assert (page["app"], page["key_start"], page["key_cancelled"]) == (None, None, False)
    assert page["reason"] == "invalid key"


async def test_a_deleted_apps_request_with_a_cancelled_key_says_both(client, engine, app_key):
    await send(client, app_key)
    async with engine.begin() as conn:
        await conn.execute(text("UPDATE apps SET name = 'Old survey', is_deleted = true"))
        await conn.execute(text("UPDATE gateway_keys SET is_cancelled = true"))
    [row] = (await listed(client))["requests"]

    page = await opened(client, row["request_id"])

    assert page["app"] == {"id": 1, "name": "Old survey", "deleted": True}
    assert (page["key_start"], page["key_cancelled"]) == (f"{app_key[:7]}…", True)


async def test_every_message_is_shown_with_its_role(client, engine):
    prompt = {
        "model": "northwind-1",
        "messages": [
            {"role": "system", "content": "Be short."},
            {"role": "user", "content": [{"type": "text", "text": "One"}, {"type": "text", "text": "Two"}]},
            {"role": "assistant", "content": ""},
        ],
    }
    await add_request(engine, "a", prompt=json.dumps(prompt))
    assert (await opened(client, "a"))["messages"] == [
        {"role": "system", "content": "Be short."},
        {"role": "user", "content": "One\nTwo"},
        {"role": "assistant", "content": ""},
    ]


async def test_characters_that_cannot_be_sent_on_do_not_break_the_page(client, engine):
    prompt = '{"messages": [{"role": "user\\ud800", "content": "a\\u0000b\\ud800"}]}'
    await add_request(engine, "a", status="refused", prompt=prompt)
    assert (await opened(client, "a"))["messages"] == [{"role": "user?", "content": "ab?"}]


@pytest.mark.parametrize(
    "prompt",
    [
        "not json",
        "",
        "[" * 100_000,
        "[1]",
        '{"model": "northwind-1"}',
        '{"messages": []}',
        '{"messages": "Hi"}',
        '{"messages": ["Hi"]}',
        '{"messages": [{"role": 5, "content": "Hi"}]}',
        '{"messages": [{"role": "user"}]}',
        '{"messages": [{"role": "user", "content": [{"type": "image_url"}]}]}',
        '{"messages": [{"role": "user", "content": null}]}',
    ],
    ids=[
        "not-json", "empty", "deeply-nested", "a-list", "no-messages", "no-message", "text-for-messages",
        "text-for-a-message", "a-number-as-role", "no-content", "a-picture", "null-content",
    ],
)
async def test_a_prompt_that_is_not_messages_is_given_as_it_was_saved(client, engine, prompt):
    await add_request(engine, "a", status="refused", prompt=prompt)
    page = await opened(client, "a")
    assert (page["messages"], page["prompt"]) == (None, prompt)


async def test_a_body_that_is_not_json_is_shown_as_sent(client, app_key):
    await post_chat(client, app_key, content=b"<script>alert(1)</script>")
    [row] = (await listed(client))["requests"]
    page = await opened(client, row["request_id"])
    assert (page["messages"], page["prompt"]) == (None, "<script>alert(1)</script>")


async def test_a_body_with_a_bom_in_front_shows_its_messages(client, app_key):
    body = '\ufeff{"model": "northwind-1", "messages": [{"role": "user", "content": "Hi"}]}'
    await post_chat(client, app_key, content=body.encode())
    [row] = (await listed(client))["requests"]

    page = await opened(client, row["request_id"])

    assert (page["status"], page["prompt"]) == ("done", None)
    assert page["messages"] == [{"role": "user", "content": "Hi"}]


@pytest.mark.parametrize("request_id", ["nothing", "%00", "a%00"])
async def test_a_request_that_does_not_exist_is_not_found(client, engine, request_id):
    await add_request(engine, "a")
    answer = await client.get(f"/api/requests/{request_id}")
    assert answer.status_code == 404
    assert answer.json()["error"] == {"type": "not_found", "message": "There is no such request"}


async def test_only_someone_logged_in_can_open_a_request(client, engine):
    await add_request(engine, "a")
    client.cookies.clear()
    assert (await client.get("/api/requests/a")).status_code == 401


# --- Task 177: the key it was sent with ---


async def key_of(browser, request_id):
    return await browser.post(f"/api/requests/{request_id}/key/show")


async def looks(engine):
    """Each look in the audit: who, at which app's key, and when."""
    return await query_rows(
        engine,
        "SELECT done_by, app_id, gateway_key_id, created_at"
        f" FROM {AUDIT} WHERE action = 'key_looked_at' ORDER BY id",
    )


@pytest.fixture
async def sent(client, app_key):
    """The ID of a request sent with the app's first key."""
    return (await send(client, app_key)).json()["id"]


async def test_the_key_is_the_one_it_was_sent_with_and_each_look_is_saved(client, engine, app_key, sent):
    await client.post("/api/apps/1/key/cancel", json={"key_id": 1})
    new_key = (await client.post("/api/apps/1/key/create")).json()["key"]
    sent_later = (await send(client, new_key)).json()["id"]
    now = datetime.now().astimezone()
    client.app.state.clock.now = lambda: now

    answers = [await key_of(client, request_id) for request_id in (sent, sent_later, sent)]

    assert [(answer.status_code, answer.json()) for answer in answers] == [
        (200, {"key": key}) for key in (app_key, new_key, app_key)
    ]
    assert await looks(engine) == [("Raj", 1, key_id, now) for key_id in (1, 2, 1)]


async def test_the_key_of_a_deleted_apps_request_can_still_be_seen(client, engine, app_key, sent):
    assert (await client.post("/api/apps/1/delete")).status_code < 300
    assert (await key_of(client, sent)).json() == {"key": app_key}
    assert len(await looks(engine)) == 1


async def test_a_viewer_is_refused_the_key_and_no_look_is_saved(client, engine, sent):
    async with viewer_of(client, engine) as viewer:
        assert refusal_of(await key_of(viewer, sent)) == (403, "not_allowed", "Only admins can do this")
    assert await looks(engine) == []


async def test_a_made_up_key_cannot_be_shown(client, engine, app_key):
    await send(client, "gw_made_up")
    [row] = (await listed(client))["requests"]
    assert refusal_of(await key_of(client, row["request_id"])) == (
        404, "not_found", "This request came with an unknown key"
    )
    assert await looks(engine) == []


@pytest.mark.parametrize("request_id", ["nothing", "%00"])
async def test_a_request_that_does_not_exist_has_no_key_to_show(client, request_id):
    assert refusal_of(await key_of(client, request_id)) == (404, "not_found", "There is no such request")


async def test_a_requests_key_is_not_given_when_the_look_cannot_be_saved(client, sent, audit_fails):
    with pytest.raises(IntegrityError):
        await key_of(client, sent)


async def test_a_requests_key_locked_with_another_secret_is_refused_plainly(client, engine, sent, monkeypatch):
    monkeypatch.setenv("GATEWAY_KEY_SECRET", Fernet.generate_key().decode())
    assert refusal_of(await key_of(client, sent)) == (500, "key_unreadable", "This key can't be shown")
    assert await looks(engine) == []


# --- Task 80: the steps ---


def told(steps):
    """Each step as (name, provider, passed, why)."""
    return [(step["name"], step["provider"], step["passed"], step["why"]) for step in steps]


def tried(provider, why=None):
    """The three steps of one try: it's answered, or `why` says how it failed."""
    return [("reserve", provider, True, None), ("try", provider, why is None, why), ("settle", provider, True, None)]


LET_THROUGH = [("key", None, True, None), ("limits", None, True, None)]


@asynccontextmanager
async def gateway_with(**providers):
    """A gateway with these stand-ins in the providers' places, and Raj logged in."""
    async with running_gateway(providers=providers) as client:
        await sign_up(client)
        yield client


async def steps_of_the_newest(client):
    newest = (await listed(client))["requests"][0]
    return (await opened(client, newest["request_id"]))["steps"]


async def test_an_answered_requests_steps_are_in_order_with_their_times(client, app_key):
    page = await sent_and_opened(client, app_key)
    steps = page["steps"]

    assert told(steps) == LET_THROUGH + tried("northwind")
    assert [step["kind"] for step in steps] == ["check", "check", "check", "try", "check"]
    assert steps[3]["model"] == "northwind-1"
    assert all(step["ms"] >= 0 for step in steps)
    starts = [datetime.fromisoformat(step["started_at"]) for step in steps]
    assert starts == sorted(starts)
    assert starts[0] == datetime.fromisoformat(page["sent_at"])


async def test_a_backups_steps_show_both_tries_and_why_it_switched(engine, app_key):
    await add_budget(engine, "openai")
    async with gateway_with(northwind=fails("silent"), openai=answers_with(1, 1)) as client:
        await send(client, app_key)
        steps = await steps_of_the_newest(client)

    assert told(steps) == LET_THROUGH + tried("northwind", "Northwind AI went silent, tried OpenAI") + tried("openai")


@pytest.mark.parametrize(
    ("kind", "words"),
    [("too_fast", "had too many requests"), ("out_of_money", "is out of money"), ("key_refused", "refused our key")],
)
async def test_each_kind_of_failure_is_said_in_words(engine, app_key, kind, words):
    await add_budget(engine, "openai")
    async with gateway_with(northwind=fails(kind), openai=answers_with(1, 1)) as client:
        await send(client, app_key)
        steps = await steps_of_the_newest(client)

    assert steps[3]["why"] == f"Northwind AI {words}, tried OpenAI"


async def test_a_retrys_steps_say_it_was_tried_again(app_key):
    async with gateway_with(northwind=TakesTurns(fails(), answers_with(1, 1))) as client:
        await send(client, app_key)
        steps = await steps_of_the_newest(client)

    again = "Northwind AI had a small hiccup, tried it again"
    assert told(steps) == LET_THROUGH + tried("northwind", again) + tried("northwind")


async def test_after_the_last_try_nothing_more_was_tried(app_key):
    async with gateway_with(northwind=fails("written_wrong")) as client:
        await send(client, app_key)
        steps = await steps_of_the_newest(client)

    assert told(steps) == LET_THROUGH + tried("northwind", "Northwind AI couldn't read the request")


async def test_a_hang_up_is_not_said_to_be_the_providers_failure(app_key):
    hung_up = FakeProvider(ProviderChunk(text="Hello"), error=ProviderError("the app hung up", kind=None))
    async with gateway_with(northwind=hung_up) as client:
        await send(client, app_key, stream=True)
        steps = await steps_of_the_newest(client)

    assert told(steps) == LET_THROUGH + tried("northwind", "the app hung up")


async def test_a_backup_without_budget_ends_at_the_reserve_and_says_why(app_key):
    async with gateway_with(northwind=fails("silent")) as client:
        await send(client, app_key)
        steps = await steps_of_the_newest(client)

    refused = ("reserve", None, False, "no budget for OpenAI")
    assert told(steps) == LET_THROUGH + tried("northwind", "Northwind AI went silent") + [refused]


@pytest.mark.parametrize("backup_pays", [True, False])
async def test_a_retry_that_cannot_be_paid_says_so_at_its_own_reserve(engine, app_key, backup_pays):
    await run_sql(engine, "UPDATE budget_months SET added_amount = :one", one=reserve_of("northwind-1"))
    if backup_pays:
        await add_budget(engine, "openai")
    northwind = leaves_no_money_for_a_retry(engine, "half a reply")
    async with gateway_with(northwind=northwind, openai=answers_with(1, 1)) as client:
        await send(client, app_key)
        steps = await steps_of_the_newest(client)

    failed = "Northwind AI had a small hiccup" + (", tried OpenAI" if backup_pays else "")
    unpaid = ("reserve", "northwind", False, "not enough left to try Northwind AI again")
    backup = tried("openai") if backup_pays else [("reserve", None, False, "no budget for OpenAI")]
    assert told(steps) == LET_THROUGH + tried("northwind", failed) + [unpaid] + backup


async def test_a_blocked_requests_steps_end_at_the_check_that_blocked_it(client, engine, app_key):
    await run_sql(engine, "UPDATE apps SET max_requests_per_minute = 1")
    await send(client, app_key)
    await send(client, app_key)

    steps = await steps_of_the_newest(client)

    reason = "too many requests: requests per minute"
    assert told(steps) == [("key", None, True, None), ("limits", None, False, reason)]


async def test_a_running_requests_try_has_no_end_yet(app_key):
    northwind = HoldingProvider(expected_waiting=1)
    async with gateway_with(northwind=northwind) as client:
        sending = asyncio.create_task(send(client, app_key))
        await asyncio.wait_for(northwind.all_waiting.wait(), timeout=5)
        steps = await steps_of_the_newest(client)
        northwind.release.set()
        await sending

    assert told(steps) == LET_THROUGH + [("reserve", "northwind", True, None), ("try", "northwind", None, None)]
    assert steps[-1]["ms"] is None


async def test_a_try_the_gateway_crashed_during_has_no_time(engine, app_key):
    northwind = HoldingProvider(expected_waiting=1)
    async with gateway_with(northwind=northwind) as client:
        sending = asyncio.create_task(send(client, app_key))
        await asyncio.wait_for(northwind.all_waiting.wait(), timeout=5)
        sending.cancel()
        later = client.app.state.clock.now() + timedelta(hours=3)
        await recover_crashed_requests(create_session_factory(engine), recovered_at=later)
        steps = await steps_of_the_newest(client)

    assert told(steps)[-1] == ("try", "northwind", False, "the gateway crashed during it")
    assert steps[-1]["ms"] is None


async def test_a_request_from_before_the_checks_has_no_steps(client, engine):
    await add_request(engine, "a", attempt("openai"))

    page = await opened(client, "a")

    assert page["steps"] == []
    assert len(page["parts"]) == 1
