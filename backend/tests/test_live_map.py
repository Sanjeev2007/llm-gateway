"""Tasks 91 (the small part), 139 and 140: what the Live map counts over its timeframe, and which apps it draws."""
from datetime import date, datetime, timedelta

import pytest
from sqlalchemy import event

from tests.helpers import (
    add_budget,
    refusal_of,
    run_sql,
    running_gateway,
    send,
    set_person,
    sign_up,
    viewer_of,
)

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


async def _map(browser, **asked):
    answer = await browser.get("/api/live-map", params=asked)
    assert answer.status_code == 200, answer.text
    return answer.json()


async def _counts(browser, **asked):
    """The requests at each place that has any, by its name."""
    shown = await _map(browser, **asked)
    places = [*shown["apps"], {"name": "gateway", **shown["gateway"]}, *shown["providers"]]
    return {place["name"]: place["requests"] for place in places if place["requests"]}


async def test_apps_show_busiest_first_with_their_developers_and_requests(admin, engine):
    beta = await _add_app(engine, "beta", developers=2)
    alpha = await _add_app(engine, "Alpha", developers=1)
    quiet = await _add_app(engine, "Quiet")
    key = await _add_key(engine, beta)
    for status in ("done", "failed", "started", "refused", "refused"):
        await _add_request(engine, key, status)
    await _add_request(engine, await _add_key(engine, alpha))

    assert (await _map(admin))["apps"] == [
        {"id": beta, "name": "beta", "developers": 2, "requests": 5, "refused": 2},
        {"id": alpha, "name": "Alpha", "developers": 1, "requests": 1, "refused": 0},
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


async def _used_app(engine, ago):
    """An app with one refused request this long ago, tried at OpenAI then too, where it failed."""
    key = await _add_key(engine, await _add_app(engine, "Pilot"))
    await _add_try(engine, await _add_request(engine, key, "refused", ago=ago), "openai", failed=True, ago=ago)


def _all_numbers(shown):
    """Every number that follows the timeframe: the app's, the gateway's and OpenAI's."""
    app, gateway, openai = shown["apps"][0], shown["gateway"], shown["providers"][0]
    return [app["requests"], app["refused"], gateway["requests"], gateway["refused"], openai["requests"], openai["failed"]]


@pytest.mark.parametrize(
    ("choice", "length"),
    [("hour", 60), ("day", 24 * 60), ("3-days", 3 * 24 * 60), ("week", 7 * 24 * 60), ("month", 30 * 24 * 60)],
)
@pytest.mark.parametrize(("older", "counted"), [(timedelta(0), 1), (timedelta(microseconds=1), 0)])
async def test_each_choice_counts_from_its_start_on(admin, engine, choice, length, older, counted):
    await _used_app(engine, length * MINUTE + older)

    assert _all_numbers(await _map(admin, timeframe=choice)) == [counted] * 6


async def test_two_days_ago_counts_under_3_days_and_not_under_1_day(admin, engine):
    await _used_app(engine, timedelta(days=2))

    assert _all_numbers(await _map(admin, timeframe="3-days")) == [1] * 6
    assert _all_numbers(await _map(admin, timeframe="day")) == [0] * 6


@pytest.mark.parametrize(
    ("moment", "counted"),
    [
        (datetime(2026, 12, 19, 23, 59, 59, 999999), 0),
        (datetime(2026, 12, 20, 0, 0), 1),
        (datetime(2026, 12, 21, 23, 59, 59, 999999), 1),
        (datetime(2026, 12, 22, 0, 0), 0),
    ],
)
async def test_a_custom_timeframe_counts_from_the_first_day_to_the_end_of_the_last(admin, engine, moment, counted):
    await _used_app(engine, NOW - moment.astimezone())

    shown = await _map(admin, timeframe="custom", **{"from": "2026-12-20", "to": "2026-12-21"})

    assert _all_numbers(shown) == [counted] * 6


@pytest.mark.parametrize("asked", [{}, {"timeframe": "custom", "from": "2026-12-23", "to": "2026-12-23"}])
@pytest.mark.parametrize(("later", "counted"), [(timedelta(0), 1), (timedelta(microseconds=1), 0)])
async def test_a_timeframe_that_reaches_today_ends_now(admin, engine, asked, later, counted):
    await _used_app(engine, -later)

    assert _all_numbers(await _map(admin, **asked)) == [counted] * 6


@pytest.mark.parametrize(
    "asked",
    [
        {"timeframe": "year"},
        {"timeframe": "custom"},
        {"timeframe": "custom", "from": "2026-12-21", "to": "2026-12-20"},
    ],
)
async def test_a_wrong_timeframe_is_refused(admin, asked):
    status, kind, _ = refusal_of(await admin.get("/api/live-map", params=asked))

    assert (status, kind) == (400, "bad_request")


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

    assert (shown["apps"], shown["apps_not_shown"]) == ([], 0)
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


async def _busy_app(engine, name, requests, *, ago=MINUTE, deleted=False):
    app_id = await _add_app(engine, name, deleted=deleted)
    if requests:
        key = await _add_key(engine, app_id)
        for _ in range(requests):
            await _add_request(engine, key, ago=ago)
    return app_id


async def _drawn(browser, **asked):
    """The names of the apps on the map, in their order, and how many apps aren't on it."""
    shown = await _map(browser, **asked)
    return [app["name"] for app in shown["apps"]], shown["apps_not_shown"]


async def _24_apps(engine):
    """"busy 01" sent the most, then "busy 02" and so on to "busy 22", which sent one. Two sent nothing."""
    ids = {}
    for number in range(1, 23):
        ids[f"busy {number:02}"] = await _busy_app(engine, f"busy {number:02}", 23 - number)
    for name in ("Idle b", "idle a"):
        ids[name] = await _busy_app(engine, name, 0)
    return ids


THE_20 = [f"busy {number:02}" for number in range(1, 21)]


async def test_only_the_20_busiest_apps_are_drawn_and_the_others_are_counted(admin, engine):
    await _24_apps(engine)

    assert await _drawn(admin) == (THE_20, 4)


async def test_equally_busy_apps_go_by_name_and_capitals_do_not_count(admin, engine):
    for name, requests in [("beta", 1), ("Gamma", 2), ("Alpha", 1), ("delta", 2)]:
        await _busy_app(engine, name, requests)

    assert await _drawn(admin) == (["delta", "Gamma", "Alpha", "beta"], 0)


async def test_with_fewer_than_20_busy_apps_others_fill_the_map_by_name(admin, engine):
    await _busy_app(engine, "Zulu", 1)
    for number in range(25, 0, -1):
        await _busy_app(engine, f"quiet {number:02}", 0)

    assert await _drawn(admin) == (["Zulu", *(f"quiet {number:02}" for number in range(1, 20))], 6)


async def test_the_busiest_are_those_of_the_timeframe(admin, engine):
    for number in range(20):
        await _busy_app(engine, f"now {number:02}", 1)
    await _busy_app(engine, "yesterday", 3, ago=timedelta(hours=20))

    assert "yesterday" not in (await _drawn(admin))[0]
    assert (await _drawn(admin, timeframe="day"))[0][0] == "yesterday"


async def test_a_deleted_app_is_never_drawn_or_counted_however_busy(admin, engine):
    gone = await _busy_app(engine, "Gone", 5, deleted=True)
    await _busy_app(engine, "Pilot", 1)

    assert await _drawn(admin) == (["Pilot"], 0)
    assert await _drawn(admin, also=gone) == (["Pilot"], 0)


async def test_an_added_app_beyond_the_20_comes_first_with_its_own_numbers(admin, engine):
    ids = await _24_apps(engine)

    shown = await _map(admin, also=ids["busy 22"])

    assert [app["name"] for app in shown["apps"]] == ["busy 22", *THE_20]
    assert shown["apps"][0] == {"id": ids["busy 22"], "name": "busy 22", "developers": 0, "requests": 1, "refused": 0}
    assert shown["apps_not_shown"] == 3


async def test_an_added_app_among_the_20_moves_first_and_is_drawn_once(admin, engine):
    ids = await _24_apps(engine)

    others = [name for name in THE_20 if name != "busy 05"]
    assert await _drawn(admin, also=ids["busy 05"]) == (["busy 05", *others], 4)


async def test_an_added_app_follows_the_timeframe(admin, engine):
    ids = await _24_apps(engine)
    key = await _add_key(engine, ids["idle a"])
    await _add_request(engine, key, "refused", ago=timedelta(hours=20))

    added = (await _map(admin, also=ids["idle a"]))["apps"][0]
    assert (added["name"], added["requests"], added["refused"]) == ("idle a", 0, 0)
    added = (await _map(admin, also=ids["idle a"], timeframe="day"))["apps"][0]
    assert (added["name"], added["requests"], added["refused"]) == ("idle a", 1, 1)


async def test_adding_an_app_that_does_not_exist_changes_nothing(admin, engine):
    await _24_apps(engine)

    assert await _drawn(admin, also=999_999) == (THE_20, 4)


@pytest.mark.parametrize("also", ["Pilot", "", 0, -1, 2**31])
async def test_what_cannot_be_an_app_id_is_refused(admin, also):
    status, kind, _ = refusal_of(await admin.get("/api/live-map", params={"also": also}))

    assert (status, kind) == (400, "bad_request")


async def test_more_apps_take_no_more_queries(admin, engine):
    queries = []
    event.listen(admin.app.state.engine.sync_engine, "before_cursor_execute", lambda *args: queries.append(args[2]))

    async def queries_to_open(**asked):
        queries.clear()
        await _map(admin, **asked)
        return len(queries)

    async def add_used_app(name):
        key = await _add_key(engine, await _add_app(engine, name, developers=1))
        await _add_try(engine, await _add_request(engine, key), "northwind")

    await add_used_app("One")
    for_one = await queries_to_open()
    for number in range(2, 23):
        await add_used_app(f"App {number:02}")
    last = await _add_app(engine, "Zulu")

    assert await queries_to_open() == for_one
    assert await queries_to_open(also=last) == for_one
