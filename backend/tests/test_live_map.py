"""Task 91, the small part: what the Live map counts over the last hour."""
from datetime import date, datetime, timedelta

import pytest
from sqlalchemy import event

from tests.helpers import add_budget, run_sql, running_gateway, send, set_person, sign_up, viewer_of

NOW = datetime(2026, 12, 23, 12, 0).astimezone()
MINUTE = timedelta(minutes=1)


class FixedClock:
    def now(self) -> datetime:
        return NOW

    def today(self) -> date:
        return NOW.date()


@pytest.fixture
async def admin(engine, key_secret):
    """Raj's browser. He signed up first, so he's the admin. For his gateway it's always noon."""
    async with running_gateway() as running:
        running.app.state.clock = FixedClock()
        await sign_up(running)
        yield running


async def _add_app(engine, name, *, deleted=False, developers=0):
    app_id = await run_sql(
        engine, "INSERT INTO apps (name, is_deleted) VALUES (:n, :d) RETURNING id", n=name, d=deleted
    )
    for number in range(developers):
        email = f"{app_id}-{number}@example.com"
        developer = await run_sql(engine, "INSERT INTO developers (name, email) VALUES ('X', :e) RETURNING id", e=email)
        await run_sql(
            engine, "INSERT INTO app_developers (app_id, developer_id) VALUES (:a, :d)", a=app_id, d=developer
        )
    return app_id


async def _add_key(engine, app_id, *, cancelled=False):
    query = "INSERT INTO gateway_keys (encrypted_key, app_id, is_cancelled) VALUES ('locked', :a, :c) RETURNING id"
    return await run_sql(engine, query, a=app_id, c=cancelled)


async def _add_request(engine, key_id=None, status="done", *, ago=MINUTE):
    query = (
        "INSERT INTO requests (request_code, gateway_key_id, status, prompt, created_at)"
        " VALUES (gen_random_uuid()::text, :k, :st, 'Hi', :s) RETURNING id"
    )
    return await run_sql(engine, query, k=key_id, st=status, s=NOW - ago)


async def _add_try(engine, request_id, provider, *, failed=False, ago=MINUTE):
    query = (
        "INSERT INTO request_attempts (request_id, ai_provider_id, created_at, is_failed)"
        " SELECT :r, id, :s, :f FROM ai_providers WHERE name = :p"
    )
    await run_sql(engine, query, r=request_id, p=provider, s=NOW - ago, f=failed)


async def _map(browser):
    answer = await browser.get("/api/live-map")
    assert answer.status_code == 200, answer.text
    return answer.json()


async def _counts(browser):
    """The requests at each place that has any, by its name."""
    shown = await _map(browser)
    places = [*shown["apps"], {"name": "gateway", **shown["gateway"]}, *shown["providers"]]
    return {place["name"]: place["requests"] for place in places if place["requests"]}


async def test_apps_show_by_name_with_their_developers_and_requests(admin, engine):
    beta = await _add_app(engine, "beta", developers=2)
    alpha = await _add_app(engine, "Alpha", developers=1)
    quiet = await _add_app(engine, "Quiet")
    key = await _add_key(engine, beta)
    for status in ("done", "failed", "started", "refused", "refused"):
        await _add_request(engine, key, status)
    await _add_request(engine, await _add_key(engine, alpha))

    assert (await _map(admin))["apps"] == [
        {"id": alpha, "name": "Alpha", "developers": 1, "requests": 1, "refused": 0},
        {"id": beta, "name": "beta", "developers": 2, "requests": 5, "refused": 2},
        {"id": quiet, "name": "Quiet", "developers": 0, "requests": 0, "refused": 0},
    ]


@pytest.mark.parametrize(("minutes", "counted"), [(59, 1), (60, 1), (61, 0)])
async def test_only_the_last_hour_counts(admin, engine, minutes, counted):
    ago = minutes * MINUTE
    key = await _add_key(engine, await _add_app(engine, "Pilot"))
    await _add_try(engine, await _add_request(engine, key, "refused", ago=ago), "openai", failed=True, ago=ago)

    shown = await _map(admin)

    assert (shown["apps"][0]["requests"], shown["apps"][0]["refused"]) == (counted, counted)
    assert shown["gateway"] == {"running": 0, "requests": counted, "refused": counted}
    assert (shown["providers"][0]["requests"], shown["providers"][0]["failed"]) == (counted, counted)


async def test_requests_of_a_cancelled_key_count_for_the_app(admin, engine):
    app_id = await _add_app(engine, "Pilot")
    await _add_request(engine, await _add_key(engine, app_id, cancelled=True))
    await _add_request(engine, await _add_key(engine, app_id))

    assert await _counts(admin) == {"Pilot": 2, "gateway": 2}


async def test_a_made_up_key_shows_only_at_the_gateway(admin, engine):
    await _add_app(engine, "Pilot")
    await _add_request(engine, None, "refused")

    assert await _counts(admin) == {"gateway": 1}
    assert (await _map(admin))["gateway"]["refused"] == 1


async def test_a_deleted_app_is_not_on_the_map_but_its_requests_went_through_the_gateway(admin, engine):
    app_id = await _add_app(engine, "Old pilot", deleted=True)
    await _add_request(engine, await _add_key(engine, app_id, cancelled=True))

    assert (await _map(admin))["apps"] == []
    assert await _counts(admin) == {"gateway": 1}


async def test_running_counts_every_request_still_waiting_for_its_answer(admin, engine):
    for ago in (MINUTE, 90 * MINUTE):
        await _add_request(engine, None, "started", ago=ago)
    await _add_request(engine)

    assert (await _map(admin))["gateway"]["running"] == 2


async def test_each_provider_counts_its_own_tries_and_the_failed_ones(admin, engine):
    request_id = await _add_request(engine)
    await _add_try(engine, request_id, "openai", failed=True)
    await _add_try(engine, request_id, "openai", failed=True)
    await _add_try(engine, request_id, "anthropic")

    shown = (await _map(admin))["providers"]
    tries = {provider["name"]: (provider["requests"], provider["failed"]) for provider in shown}

    assert tries == {"openai": (2, 2), "anthropic": (1, 0), "northwind": (0, 0)}


async def test_the_providers_are_described_as_on_the_providers_page(admin):
    await admin.post("/api/providers/openai/down")
    await admin.put("/api/providers/northwind/mode", json={"mode": "slow"})

    providers = (await _map(admin))["providers"]

    assert [(provider["name"], provider["is_down"], provider["mode"]) for provider in providers] == [
        ("openai", True, None),
        ("anthropic", False, None),
        ("northwind", False, "slow"),
    ]
    for provider in providers:
        assert (provider.pop("requests"), provider.pop("failed")) == (0, 0)
    assert providers == (await admin.get("/api/providers")).json()["providers"]


async def test_a_request_the_backup_answered_counts_at_the_backup(engine, app_key):
    await add_budget(engine, "anthropic")
    async with running_gateway() as gateway:
        await sign_up(gateway)
        # The fake provider plays Anthropic: no test reaches the real one.
        gateway.app.state.providers["anthropic"] = gateway.app.state.providers["northwind"]
        await gateway.post("/api/providers/openai/down")

        assert (await send(gateway, app_key, model="gpt-6-luna")).status_code == 200

        assert await _counts(gateway) == {"Survey chat": 1, "gateway": 1, "anthropic": 1}


async def test_no_apps(admin):
    shown = await _map(admin)

    assert shown["apps"] == []
    assert shown["gateway"] == {"running": 0, "requests": 0, "refused": 0}
    assert len(shown["providers"]) == 3


async def test_a_viewer_sees_the_same_map(admin, engine):
    await _add_request(engine, await _add_key(engine, await _add_app(engine, "Pilot")))
    async with viewer_of(admin, engine) as viewer:
        assert await _map(viewer) == await _map(admin)


async def test_not_for_someone_waiting_or_not_logged_in(admin, engine):
    await set_person(engine, "Raj", "status", "waiting")
    assert (await admin.get("/api/live-map")).status_code == 403
    admin.cookies.clear()
    assert (await admin.get("/api/live-map")).status_code == 401


async def test_more_apps_take_no_more_queries(admin, engine):
    queries = []
    event.listen(admin.app.state.engine.sync_engine, "before_cursor_execute", lambda *args: queries.append(args[2]))

    async def queries_to_open():
        queries.clear()
        await _map(admin)
        return len(queries)

    async def add_used_app(name):
        key = await _add_key(engine, await _add_app(engine, name, developers=1))
        await _add_try(engine, await _add_request(engine, key), "northwind")

    await add_used_app("One")
    for_one = await queries_to_open()
    for name in ("Two", "Three", "Four"):
        await add_used_app(name)

    assert await queries_to_open() == for_one
