"""Task 111: a request that names no model gets the app's default, which an admin picks."""
import asyncio
from datetime import datetime

import pytest
from sqlalchemy import text

from app.core.settings import SettingsError, load_settings
from app.services.key_check import WRONG_KEYS_ALLOWED
from app.services.providers import build_providers
from app.services.providers.base import ProviderChunk
from tests.helpers import (
    FakeProvider,
    add_budget,
    make_settings,
    mark_down,
    post_chat,
    queries_of,
    query_rows,
    refusal_of,
    run_sql,
    running_gateway,
    send,
    sign_up,
    viewer_of,
    write_settings_file,
)

NO_MODEL = {"messages": [{"role": "user", "content": "Hi"}]}
DEFAULT = "SELECT default_model_name FROM apps"
RECORDS = "SELECT action, app_id, old_value, new_value FROM audit_records ORDER BY id"
TRIED = "SELECT model_name FROM request_attempts ORDER BY id"


@pytest.fixture
async def admin(engine, app_key):
    """Raj's browser. He's the admin. There's one app, "Survey chat", with a budget at Northwind only."""
    # Northwind AI for real, which is made up, and a stand-in for Anthropic.
    anthropic = FakeProvider(ProviderChunk(text="ok", tokens_in=1, tokens_out=1))
    async with running_gateway(providers=build_providers() | {"anthropic": anthropic}) as running:
        await sign_up(running)
        running.key = app_key
        yield running


async def _pick(browser, model, app_id=1):
    return await browser.post(f"/api/apps/{app_id}/default-model", json={"model": model})


async def _ask(browser, **body):
    return await post_chat(browser, browser.key, json=NO_MODEL | body)


async def _ask_for_the_default(browser, key):
    return await browser.get("/v1/default-model", headers={"Authorization": f"Bearer {key}"} if key else {})


async def test_the_audit_has_the_time_the_change_was_made_not_asked_for(admin, engine):
    async with engine.connect() as holder:
        await holder.execute(text("SELECT 1 FROM apps FOR UPDATE"))
        change = asyncio.create_task(_pick(admin, "northwind-1"))
        await asyncio.sleep(0.3)  # the change now waits for the app
        freed_at = datetime.now().astimezone()
        await holder.rollback()
    await change

    [(changed_at,)] = await query_rows(engine, "SELECT created_at FROM audit_records")
    assert changed_at >= freed_at


async def test_an_app_starts_with_luna(admin):
    assert (await admin.get("/api/apps/1")).json()["default_model"] == "gpt-6-luna"


async def test_the_picked_default_answers_the_next_request_that_names_no_model(admin, engine):
    answer = await _pick(admin, "northwind-1")

    assert (answer.status_code, answer.json()) == (200, {"default_model": "northwind-1"})
    reply = await _ask(admin)
    assert (reply.status_code, reply.json()["model"]) == (200, "northwind-1")
    assert await query_rows(engine, TRIED) == [("northwind-1",)]
    assert (await admin.get("/api/apps/1")).json()["default_model"] == "northwind-1"


async def test_a_request_that_names_a_model_gets_that_one(admin, engine):
    await add_budget(engine, "openai")  # so the default could be paid: it just isn't asked for
    reply = await send(admin, admin.key, model="northwind-1")

    assert (reply.status_code, reply.json()["model"]) == (200, "northwind-1")
    assert await query_rows(engine, TRIED) == [("northwind-1",)]


async def test_the_default_costs_its_own_providers_budget(admin, engine):
    """All apps of today start with gpt-6-luna: without an OpenAI budget there's nothing to pay it with."""
    reply = await _ask(admin)

    assert refusal_of(reply)[::2] == (402, "no budget for OpenAI")
    assert await query_rows(engine, TRIED) == []


async def test_the_audit_shows_the_old_and_the_new_default(admin, engine):
    await _pick(admin, "northwind-1")
    await _pick(admin, "claude-haiku-5-5")

    assert await query_rows(engine, RECORDS) == [
        ("default_model_changed", 1, "gpt-6-luna", "northwind-1"),
        ("default_model_changed", 1, "northwind-1", "claude-haiku-5-5"),
    ]
    record = (await admin.get("/api/audit")).json()["records"][0]
    assert (record["who"], record["what"]) == ("Raj", "Survey chat's default model")
    assert (record["from"], record["to"]) == ("northwind-1", "claude-haiku-5-5")


async def test_the_same_model_again_makes_no_record(admin, engine):
    assert (await _pick(admin, "gpt-6-luna")).status_code == 200
    assert await query_rows(engine, RECORDS) == []


@pytest.mark.parametrize("model", ["gpt-9", "", " northwind-1", None, 5])
async def test_only_a_model_of_the_settings_can_be_picked(admin, engine, model):
    answer = await _pick(admin, model)

    assert answer.status_code == 400
    assert await query_rows(engine, DEFAULT) == [("gpt-6-luna",)]
    assert await query_rows(engine, RECORDS) == []


async def test_a_deleted_apps_default_cannot_be_changed(admin, engine):
    await admin.post("/api/apps/1/delete")

    assert (await _pick(admin, "northwind-1")).status_code == 409
    assert await query_rows(engine, DEFAULT) == [("gpt-6-luna",)]


async def test_a_viewer_sees_the_default_and_the_models_but_cannot_change_it(admin, engine):
    async with viewer_of(admin, engine) as mia:
        assert (await mia.get("/api/apps/1")).json()["default_model"] == "gpt-6-luna"
        assert (await mia.get("/api/models")).status_code == 200
        assert (await _pick(mia, "northwind-1")).status_code == 403
    assert await query_rows(engine, DEFAULT) == [("gpt-6-luna",)]


async def test_the_models_are_the_settings_ones_with_their_providers(admin):
    assert (await admin.get("/api/models")).json() == {
        "models": [
            {"name": "gpt-6-luna", "provider": "openai"},
            {"name": "claude-haiku-5-5", "provider": "anthropic"},
            {"name": "northwind-1", "provider": "northwind"},
        ],
        "default": "gpt-6-luna",
    }


async def test_a_new_app_starts_with_the_settings_default(engine, key_secret):
    async with running_gateway(make_settings(default_model="claude-haiku-5-5")) as admin:
        await sign_up(admin)
        new = {
            "name": "Pilot",
            "developers": [{"name": "Sam", "email": "sam@example.com"}],
            "budgets": [
                {"provider": provider, "monthly_amount": "1", "alert_amount": None} for provider in ("openai", "anthropic", "northwind")
            ],
        }
        added = await admin.post("/api/apps", json=new)
        assert added.status_code == 200, added.text

    assert await query_rows(engine, DEFAULT) == [("claude-haiku-5-5",)]


async def test_a_default_that_left_the_settings_is_an_unknown_model_and_nothing_is_called(engine, app_key):
    await run_sql(engine, "UPDATE apps SET default_model_name = 'gpt-old'")
    spy = FakeProvider()
    async with running_gateway(providers={"northwind": spy}) as gateway:
        reply = await post_chat(gateway, app_key, json=NO_MODEL)

    assert refusal_of(reply)[::2] == (400, "bad request: unknown model 'gpt-old'")
    assert spy.called is False
    assert await query_rows(engine, "SELECT status FROM requests") == [("refused",)]


@pytest.mark.parametrize("model", ["", "  ", None, 7, ["northwind-1"]])
async def test_a_model_that_is_there_but_wrong_is_not_replaced_by_the_default(engine, app_key, model):
    await run_sql(engine, "UPDATE apps SET default_model_name = 'northwind-1'")
    spy = FakeProvider()
    async with running_gateway(providers={"northwind": spy}) as gateway:
        reply = await post_chat(gateway, app_key, json=NO_MODEL | {"model": model})

    assert refusal_of(reply)[::2] == (400, "bad request: model is required")
    assert spy.called is False


async def test_the_default_is_read_with_the_key_not_in_a_query_of_its_own(admin, engine):
    await _pick(admin, "northwind-1")
    await send(admin, admin.key)  # the first request of a month also makes it

    named = await queries_of(admin, lambda browser: send(browser, browser.key))
    unnamed = await queries_of(admin, _ask)

    assert len(unnamed) == len(named)


async def _listed_and_opened(browser):
    """The newest request as the list and as its own page say it."""
    listed = (await browser.get("/api/requests")).json()["requests"][0]
    opened = (await browser.get(f"/api/requests/{listed['request_id']}")).json()
    assert (opened["default_model"], opened["backup"]) == (listed["default_model"], listed["backup"])
    return listed, opened


async def test_requests_say_that_the_default_answered(admin):
    await _pick(admin, "northwind-1")
    await _ask(admin)

    listed, _ = await _listed_and_opened(admin)

    assert (listed["default_model"], listed["backup"]) == ("northwind-1", False)


async def test_a_request_that_named_its_model_says_nothing_of_a_default(admin):
    await send(admin, admin.key)

    listed, _ = await _listed_and_opened(admin)

    assert listed["default_model"] is None


async def test_the_default_of_then_is_read_from_the_audit(admin, engine):
    """OpenAI is down, so the backup of the default answers. Whether it was one goes by the default of then."""
    await add_budget(engine, "anthropic")
    await mark_down(admin, "openai")
    await _ask(admin)  # before any change: what the first change was from
    await _pick(admin, "claude-haiku-5-5")

    listed, opened = await _listed_and_opened(admin)

    assert (listed["default_model"], listed["backup"]) == ("claude-haiku-5-5", True)
    assert opened["backup_reason"] == "OpenAI was marked down"

    await _pick(admin, "northwind-1")
    listed, _ = await _listed_and_opened(admin)
    assert (listed["default_model"], listed["backup"]) == ("claude-haiku-5-5", True)


async def test_the_default_between_two_changes_is_the_one_set_before(admin, engine):
    await _pick(admin, "northwind-1")
    await _ask(admin)
    await _pick(admin, "claude-haiku-5-5")

    listed, _ = await _listed_and_opened(admin)

    assert (listed["default_model"], listed["backup"]) == ("northwind-1", False)


@pytest.mark.parametrize(
    ("set_up", "default", "reason"),
    [
        ("SELECT 1", "gpt-6-luna", "no budget for OpenAI"),
        ("UPDATE budget_months SET spent_amount = 50", "northwind-1", "over budget for Northwind AI"),
        ("UPDATE apps SET max_requests_per_minute = 1", "northwind-1", "too many requests: requests per minute"),
        ("SELECT 1", "gpt-old", "bad request: unknown model 'gpt-old'"),
    ],
)
async def test_a_refused_request_still_says_that_it_asked_for_the_default(admin, engine, set_up, default, reason):
    await run_sql(engine, "UPDATE apps SET default_model_name = :model", model=default)
    await send(admin, admin.key)  # one that counts towards the limit
    await run_sql(engine, set_up)
    assert (await _ask(admin)).json()["error"]["message"] == reason

    listed, _ = await _listed_and_opened(admin)

    assert (listed["default_model"], listed["backup"]) == (default, False)


async def test_a_request_refused_before_it_was_read_says_nothing_of_a_default(admin, engine):
    await run_sql(engine, "UPDATE gateway_keys SET is_cancelled = true")
    await _ask(admin)

    listed, _ = await _listed_and_opened(admin)

    assert listed["default_model"] is None


async def test_a_made_up_key_has_no_default(admin):
    await post_chat(admin, "gw_made_up", json=NO_MODEL)

    listed, _ = await _listed_and_opened(admin)

    assert listed["default_model"] is None


def test_an_older_settings_file_without_a_default_still_works(tmp_path):
    path = write_settings_file(tmp_path)
    path.write_text(
        "\n".join(line for line in path.read_text().splitlines() if not line.startswith("default_model:"))
    )

    assert load_settings(path).default_model == "gpt-6-luna"


def test_a_default_that_is_no_model_stops_the_start(tmp_path):
    with pytest.raises(SettingsError, match="default_model 'gpt-9' is not in the models list"):
        load_settings(write_settings_file(tmp_path, default_model="gpt-9"))


# --- Task 173: an app can ask which model its default is ---


async def test_an_app_is_told_its_default_as_it_is_now_and_nothing_is_saved(admin, engine):
    first = await _ask_for_the_default(admin, admin.key)
    await _pick(admin, "northwind-1")
    after_the_change = await _ask_for_the_default(admin, admin.key)

    assert (first.status_code, first.json()) == (200, {"model": "gpt-6-luna"})
    assert after_the_change.json() == {"model": "northwind-1"}
    assert await query_rows(engine, "SELECT 1 FROM requests") == []


async def test_asking_for_the_default_counts_for_no_limit(admin, engine):
    await run_sql(engine, "UPDATE apps SET max_requests_per_minute = 1")
    assert [(await _ask_for_the_default(admin, admin.key)).status_code for _ in range(3)] == [200] * 3
    assert (await send(admin, admin.key)).status_code == 200


@pytest.mark.parametrize(
    ("change", "key", "refusal"),
    [
        (None, None, (401, "invalid_key", "invalid key")),
        (None, "gw_made_up", (401, "invalid_key", "invalid key")),
        ("UPDATE gateway_keys SET is_cancelled = true", "", (401, "key_cancelled", "key cancelled")),
        ("UPDATE apps SET is_deleted = true", "", (401, "app_deleted", "app deleted")),
    ],
)
async def test_a_key_that_does_not_work_is_refused_as_for_a_chat(admin, engine, change, key, refusal):
    if change:
        await run_sql(engine, change)
        key = admin.key
    assert refusal_of(await _ask_for_the_default(admin, key)) == refusal
    assert refusal_of(await send(admin, key)) == refusal


async def test_made_up_keys_count_for_the_flood_protection_here_too(admin):
    for _ in range(WRONG_KEYS_ALLOWED):
        await _ask_for_the_default(admin, "gw_made_up")

    too_many = (429, "too_many_wrong_keys", "too many wrong keys, try again later")
    assert refusal_of(await _ask_for_the_default(admin, "gw_made_up")) == too_many
    assert refusal_of(await send(admin, "gw_made_up")) == too_many  # one count for both
    assert (await _ask_for_the_default(admin, admin.key)).status_code == 200
