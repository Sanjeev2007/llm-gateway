"""Task 66: one request's page: what was asked, what came back and what each attempt cost."""
from datetime import timedelta
from decimal import Decimal
import json

import pytest
from sqlalchemy import text

from app.core.db import create_session_factory
from app.services.audit import add_audit_record
from tests.helpers import make_settings, mark_down, post_chat, running_gateway, save_provider, send, sign_up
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
