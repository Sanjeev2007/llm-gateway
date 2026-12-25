"""Tasks 91 (the small part), 139, 140, 141 and 149: what the Live map counts over its timeframe, which apps it
draws, the numbers of the others, and its four tiles."""
from datetime import datetime, timedelta
from decimal import Decimal

import pytest

from tests.helpers import (
    StoppedClock,
    add_budget,
    add_unusable_key,
    queries_of,
    refusal_of,
    run_sql,
    running_gateway,
    save_provider,
    send,
    set_person,
    sign_up,
    viewer_of,
)

NOW = datetime(2026, 12, 23, 12, 0).astimezone()
MINUTE = timedelta(minutes=1)


@pytest.fixture
async def admin(engine, key_secret):
    """Raj's browser. He signed up first, so he's the admin. For his gateway it's always noon."""
    async with running_gateway() as running:
        running.app.state.clock = StoppedClock(NOW)
        await sign_up(running)
        yield running


async def _add_app(engine, name, *, deleted=False):
    return await run_sql(engine, "INSERT INTO apps (name, is_deleted) VALUES (:n, :d) RETURNING id", n=name, d=deleted)


async def _add_request(engine, key_id=None, status="done", *, ago=MINUTE):
    query = (
        "INSERT INTO requests (request_code, gateway_key_id, status, prompt, created_at)"
        " VALUES (gen_random_uuid()::text, :k, :st, 'Hi', :s) RETURNING id"
    )
    return await run_sql(engine, query, k=key_id, st=status, s=NOW - ago)


async def _add_try(engine, request_id, provider, *, failed=False, running=False, ago=MINUTE):
    query = (
        "INSERT INTO request_attempts (request_id, ai_provider_id, created_at, ended_at, is_failed)"
        " SELECT :r, id, :s, :e, :f FROM ai_providers WHERE name = :p"
    )
    ended = None if running else NOW - ago
    await run_sql(engine, query, r=request_id, p=provider, s=NOW - ago, e=ended, f=failed)


async def _map(browser, **asked):
    answer = await browser.get("/api/live-map", params=asked)
    assert answer.status_code == 200, answer.text
    return answer.json()


async def _counts(browser, **asked):
    """The requests at each place that has any, by its name. At a provider: its tries that are over."""
    shown = await _map(browser, **asked)
    places = [*shown["apps"], {"name": "gateway", **shown["gateway"]}]
    counts = {place["name"]: place["requests"] for place in places}
    counts |= {provider["name"]: provider["answered"] + provider["failed"] for provider in shown["providers"]}
    return {name: count for name, count in counts.items() if count}


async def test_apps_show_busiest_first_with_their_requests_refused_and_failed(admin, engine):
    beta = await _add_app(engine, "beta")
    alpha = await _add_app(engine, "Alpha")
    quiet = await _add_app(engine, "Quiet")
    key = await add_unusable_key(engine, beta)
    for status in ("done", "failed", "started", "refused", "refused"):
        await _add_request(engine, key, status)
    await _add_request(engine, await add_unusable_key(engine, alpha))

    assert (await _map(admin))["apps"] == [
        {"id": beta, "name": "beta", "requests": 5, "refused": 2, "failed": 1},
        {"id": alpha, "name": "Alpha", "requests": 1, "refused": 0, "failed": 0},
        {"id": quiet, "name": "Quiet", "requests": 0, "refused": 0, "failed": 0},
    ]


@pytest.mark.parametrize(("minutes", "counted"), [(59, 1), (60, 1), (61, 0)])
async def test_only_the_last_hour_counts(admin, engine, minutes, counted):
    ago = minutes * MINUTE
    key = await add_unusable_key(engine, await _add_app(engine, "Pilot"))
    await _add_try(engine, await _add_request(engine, key, "refused", ago=ago), "openai", failed=True, ago=ago)

    shown = await _map(admin)

    assert (shown["apps"][0]["requests"], shown["apps"][0]["refused"]) == (counted, counted)
    assert shown["gateway"] == {"running": 0, "requests": counted, "refused": counted, "unknown_key": 0}
    assert (shown["providers"][0]["answered"], shown["providers"][0]["failed"]) == (0, counted)


async def _used_app(engine, ago):
    """An app with one refused request this long ago, tried at OpenAI then too, where it failed."""
    key = await add_unusable_key(engine, await _add_app(engine, "Pilot"))
    await _add_try(engine, await _add_request(engine, key, "refused", ago=ago), "openai", failed=True, ago=ago)


def _all_numbers(shown):
    """Every number that follows the timeframe: the app's, the gateway's and OpenAI's."""
    app, gateway, openai = shown["apps"][0], shown["gateway"], shown["providers"][0]
    return [app["requests"], app["refused"], gateway["requests"], gateway["refused"], openai["failed"]]


@pytest.mark.parametrize(
    ("choice", "length"),
    [("hour", 60), ("day", 24 * 60), ("3-days", 3 * 24 * 60), ("week", 7 * 24 * 60), ("month", 30 * 24 * 60)],
)
@pytest.mark.parametrize(("older", "counted"), [(timedelta(0), 1), (timedelta(microseconds=1), 0)])
async def test_each_choice_counts_from_its_start_on(admin, engine, choice, length, older, counted):
    await _used_app(engine, length * MINUTE + older)

    assert _all_numbers(await _map(admin, timeframe=choice)) == [counted] * 5


async def test_two_days_ago_counts_under_3_days_and_not_under_1_day(admin, engine):
    await _used_app(engine, timedelta(days=2))

    assert _all_numbers(await _map(admin, timeframe="3-days")) == [1] * 5
    assert _all_numbers(await _map(admin, timeframe="day")) == [0] * 5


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

    assert _all_numbers(shown) == [counted] * 5


@pytest.mark.parametrize("asked", [{}, {"timeframe": "custom", "from": "2026-12-23", "to": "2026-12-23"}])
@pytest.mark.parametrize(("later", "counted"), [(timedelta(0), 1), (timedelta(microseconds=1), 0)])
async def test_a_timeframe_that_reaches_today_ends_now(admin, engine, asked, later, counted):
    await _used_app(engine, -later)

    assert _all_numbers(await _map(admin, **asked)) == [counted] * 5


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
    await _add_request(engine, await add_unusable_key(engine, app_id, cancelled=True))
    await _add_request(engine, await add_unusable_key(engine, app_id))

    assert await _counts(admin) == {"Pilot": 2, "gateway": 2}


async def test_a_made_up_key_shows_only_at_the_gateway(admin, engine):
    await _add_app(engine, "Pilot")
    await _add_request(engine, None, "refused")

    assert await _counts(admin) == {"gateway": 1}
    assert (await _map(admin))["gateway"]["refused"] == 1


async def test_a_deleted_app_is_not_on_the_map_but_its_requests_went_through_the_gateway(admin, engine):
    app_id = await _add_app(engine, "Old pilot", deleted=True)
    await _add_request(engine, await add_unusable_key(engine, app_id, cancelled=True))

    assert (await _map(admin))["apps"] == []
    assert await _counts(admin) == {"gateway": 1}


async def test_running_counts_every_request_still_waiting_for_its_answer(admin, engine):
    for ago in (MINUTE, 90 * MINUTE):
        await _add_request(engine, None, "started", ago=ago)
    await _add_request(engine)

    assert (await _map(admin))["gateway"]["running"] == 2


async def test_each_provider_counts_its_own_tries_answered_and_failed(admin, engine):
    request_id = await _add_request(engine)
    await _add_try(engine, request_id, "openai", failed=True)
    await _add_try(engine, request_id, "openai", failed=True)
    await _add_try(engine, request_id, "openai")
    await _add_try(engine, request_id, "anthropic")

    shown = (await _map(admin))["providers"]
    tries = {provider["name"]: (provider["answered"], provider["failed"]) for provider in shown}

    assert tries == {"openai": (1, 2), "anthropic": (1, 0), "northwind": (0, 0)}


async def test_a_running_try_is_neither_answered_nor_failed(admin, engine):
    await _add_try(engine, await _add_request(engine, status="started"), "openai", running=True)

    openai = (await _map(admin))["providers"][0]

    assert (openai["answered"], openai["failed"]) == (0, 0)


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
        assert (provider.pop("answered"), provider.pop("failed")) == (0, 0)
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

    assert (shown["apps"], shown["other_apps"]) == ([], [])
    assert shown["gateway"] == {"running": 0, "requests": 0, "refused": 0, "unknown_key": 0}
    assert len(shown["providers"]) == 3


async def test_a_viewer_sees_the_same_map(admin, engine):
    await _add_request(engine, await add_unusable_key(engine, await _add_app(engine, "Pilot")))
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
        key = await add_unusable_key(engine, app_id)
        for _ in range(requests):
            await _add_request(engine, key, ago=ago)
    return app_id


async def _drawn(browser, **asked):
    """The names of the apps with a place of their own, in their order."""
    return [app["name"] for app in (await _map(browser, **asked))["apps"]]


async def _others(browser, ids, **asked):
    """The names of the other apps that sent something, in their order."""
    names = {app_id: name for name, app_id in ids.items()}
    return [names[app["id"]] for app in (await _map(browser, **asked))["other_apps"]]


async def _24_apps(engine):
    """"busy 01" sent the most, then "busy 02" and so on to "busy 22", which sent one. Two sent nothing."""
    ids = {}
    for number in range(1, 23):
        ids[f"busy {number:02}"] = await _busy_app(engine, f"busy {number:02}", 23 - number)
    for name in ("Idle b", "idle a"):
        ids[name] = await _busy_app(engine, name, 0)
    return ids


THE_20 = [f"busy {number:02}" for number in range(1, 21)]


async def test_the_20_busiest_apps_have_a_place_and_the_others_that_sent_something_are_listed(admin, engine):
    ids = await _24_apps(engine)

    assert await _drawn(admin) == THE_20
    # The two that sent nothing are in neither.
    assert (await _map(admin))["other_apps"] == [
        {"id": ids["busy 21"], "requests": 2, "refused": 0, "failed": 0},
        {"id": ids["busy 22"], "requests": 1, "refused": 0, "failed": 0},
    ]


async def test_an_other_apps_numbers_are_its_own(admin, engine):
    ids = await _24_apps(engine)
    key = await add_unusable_key(engine, ids["idle a"])
    for status in ("refused", "failed", "failed"):
        await _add_request(engine, key, status)
    # Three like "busy 20", after it by name.
    others = (await _map(admin))["other_apps"]

    assert others[0] == {"id": ids["idle a"], "requests": 3, "refused": 1, "failed": 2}


async def test_equally_busy_apps_go_by_name_and_capitals_do_not_count(admin, engine):
    for name, requests in [("beta", 1), ("Gamma", 2), ("Alpha", 1), ("delta", 2)]:
        await _busy_app(engine, name, requests)

    assert await _drawn(admin) == ["delta", "Gamma", "Alpha", "beta"]


async def test_with_fewer_than_20_busy_apps_others_fill_the_map_by_name(admin, engine):
    await _busy_app(engine, "Zulu", 1)
    for number in range(25, 0, -1):
        await _busy_app(engine, f"quiet {number:02}", 0)

    assert await _drawn(admin) == ["Zulu", *(f"quiet {number:02}" for number in range(1, 20))]
    assert (await _map(admin))["other_apps"] == []


async def test_the_busiest_are_those_of_the_timeframe(admin, engine):
    for number in range(20):
        await _busy_app(engine, f"now {number:02}", 1)
    await _busy_app(engine, "yesterday", 3, ago=timedelta(hours=20))

    assert "yesterday" not in await _drawn(admin)
    assert (await _map(admin))["other_apps"] == []
    assert (await _drawn(admin, timeframe="day"))[0] == "yesterday"


async def test_a_deleted_app_is_in_neither_list_however_busy(admin, engine):
    gone = await _busy_app(engine, "Gone", 5, deleted=True)
    await _busy_app(engine, "Pilot", 1)

    for asked in ({}, {"also": gone}):
        shown = await _map(admin, **asked)
        assert ([app["name"] for app in shown["apps"]], shown["other_apps"]) == (["Pilot"], [])


async def test_an_added_app_beyond_the_20_comes_first_and_leaves_the_others(admin, engine):
    ids = await _24_apps(engine)

    shown = await _map(admin, also=ids["busy 22"])

    assert [app["name"] for app in shown["apps"]] == ["busy 22", *THE_20]
    assert shown["apps"][0] == {"id": ids["busy 22"], "name": "busy 22", "requests": 1, "refused": 0, "failed": 0}
    assert await _others(admin, ids, also=ids["busy 22"]) == ["busy 21"]


async def test_an_added_app_among_the_20_moves_first_and_is_drawn_once(admin, engine):
    ids = await _24_apps(engine)

    others = [name for name in THE_20 if name != "busy 05"]
    assert await _drawn(admin, also=ids["busy 05"]) == ["busy 05", *others]
    assert await _others(admin, ids, also=ids["busy 05"]) == ["busy 21", "busy 22"]


async def test_an_added_app_follows_the_timeframe(admin, engine):
    ids = await _24_apps(engine)
    key = await add_unusable_key(engine, ids["idle a"])
    await _add_request(engine, key, "refused", ago=timedelta(hours=20))

    added = (await _map(admin, also=ids["idle a"]))["apps"][0]
    assert (added["name"], added["requests"], added["refused"]) == ("idle a", 0, 0)
    added = (await _map(admin, also=ids["idle a"], timeframe="day"))["apps"][0]
    assert (added["name"], added["requests"], added["refused"]) == ("idle a", 1, 1)


async def test_adding_an_app_that_does_not_exist_changes_nothing(admin, engine):
    await _24_apps(engine)

    assert await _drawn(admin, also=999_999) == THE_20


@pytest.mark.parametrize("also", ["Pilot", "", 0, -1, 2**31])
async def test_what_cannot_be_an_app_id_is_refused(admin, also):
    status, kind, _ = refusal_of(await admin.get("/api/live-map", params={"also": also}))

    assert (status, kind) == (400, "bad_request")


async def test_more_apps_take_no_more_queries(admin, engine):
    async def queries_to_open(**asked):
        return len(await queries_of(admin, lambda browser: _map(browser, **asked)))

    async def add_used_app(name):
        key = await add_unusable_key(engine, await _add_app(engine, name))
        await _add_try(engine, await _add_request(engine, key), "northwind")

    await add_used_app("One")
    for_one = await queries_to_open()
    for number in range(2, 23):
        await add_used_app(f"App {number:02}")
    last = await _add_app(engine, "Zulu")

    assert await queries_to_open() == for_one
    assert await queries_to_open(also=last) == for_one


async def test_the_apps_the_others_unknown_keys_and_deleted_apps_add_up_to_the_gateway(admin, engine):
    ids = await _24_apps(engine)  # 22 apps sent 1 + 2 + … + 22 = 253
    deleted = await _busy_app(engine, "Gone", 3, deleted=True)
    for status in ("refused", "refused"):
        await _add_request(engine, None, status)
    running = await add_unusable_key(engine, ids["idle a"])
    await _add_request(engine, running, "started")

    shown = await _map(admin, also=ids["busy 22"])

    drawn = sum(app["requests"] for app in shown["apps"])
    others = sum(app["requests"] for app in shown["other_apps"])
    assert deleted not in [app["id"] for app in shown["apps"] + shown["other_apps"]]
    assert (drawn, others, shown["gateway"]["unknown_key"]) == (251, 3, 2)
    assert shown["gateway"]["requests"] == drawn + others + 2 + 3


# The four tiles (task 141). NOW is 23 Dec 12:00, so "the last hour" starts at 11:00 and the period before at 10:00.


async def _requests(engine, key_id, *sent):
    """One request for each (minutes ago, status, seconds until its reply or None)."""
    for minutes, status, took in sent:
        await run_sql(
            engine,
            "INSERT INTO requests (request_code, gateway_key_id, prompt, status, created_at, replied_at)"
            " VALUES (gen_random_uuid(), :key, 'Hi', :status, :at, :replied)",
            key=key_id,
            status=status,
            at=NOW - timedelta(minutes=minutes),
            replied=None if took is None else NOW - timedelta(minutes=minutes) + timedelta(seconds=took),
        )


async def _tiles(browser, **asked):
    return (await _map(browser, **asked))["tiles"]


async def test_tiles_against_numbers_added_up_by_hand(admin, engine):
    key = await add_unusable_key(engine, await _add_app(engine, "Survey chat"))
    deleted = await add_unusable_key(engine, await _add_app(engine, "Old bot", deleted=True))
    await _requests(
        engine,
        key,
        # The last hour: 4 done (1, 2, 3 and 6 s), 1 failed, 1 refused, 1 still running.
        (2, "done", 1),
        (7, "done", 2),
        (31, "done", 3),
        (58, "failed", 40),
        (59, "refused", 0),
        (1, "started", None),
        # The hour before: 1 done in 5 s, 1 refused.
        (90, "done", 5),
        (119, "refused", 0),
        # Longer ago than both.
        (121, "done", 100),
    )
    # A deleted app's requests and a made-up key's arrived too.
    await _requests(engine, deleted, (3, "done", 6))
    await _requests(engine, None, (4, "refused", 0))

    tiles = await _tiles(admin)

    per_minute = tiles["requests_per_minute"]
    assert (per_minute["value"], per_minute["before"]) == (pytest.approx(8 / 60), pytest.approx(2 / 60))
    # 12 parts of 5 minutes, oldest first: 59 and 58, then 31, 7, then 4, 3, 2 and 1.
    assert per_minute["trend"] == pytest.approx([0.4, 0, 0, 0, 0, 0.2, 0, 0, 0, 0, 0.2, 0.8])

    answered = tiles["answered"]
    # Done ÷ (done + failed + refused). The one still running counts neither way.
    assert (answered["value"], answered["before"]) == (pytest.approx(4 / 7), 0.5)
    assert (answered["refused"], answered["failed"]) == (2, 1)
    assert answered["trend"] == [0, None, None, None, None, 1, None, None, None, None, 1, pytest.approx(2 / 3)]

    # Of the answered ones only, 1, 2, 3 and 6 s: 95 of 100 are beaten by 3 + 0.85 × 3 = 5.55 s. Half by 2.5 s.
    assert tiles["reply_time"] == {
        "p95_ms": 5550,
        "before_p95_ms": 5000,
        "median_ms": 2500,
        "trend": [None, None, None, None, None, 3000, None, None, None, None, 2000, 5750],
    }


async def test_reply_time_is_the_requests_pages(admin, engine):
    key = await add_unusable_key(engine, await _add_app(engine, "Survey chat"))
    await _requests(engine, key, (2, "done", 1.2345))

    listed = (await admin.get("/api/requests")).json()["requests"]

    assert (await _tiles(admin))["reply_time"]["p95_ms"] == listed[0]["took_ms"]


async def test_tiles_without_requests_in_the_timeframe(admin, engine):
    key = await add_unusable_key(engine, await _add_app(engine, "Survey chat"))
    # In the period before only.
    await _requests(engine, key, (90, "done", 1))

    tiles = await _tiles(admin)

    assert (tiles["requests_per_minute"], tiles["answered"], tiles["reply_time"]) == (None, None, None)
    assert tiles["spent"] == {"amount": "0.00", "budget": "0.00"}


async def test_tiles_without_a_period_before(admin, engine):
    key = await add_unusable_key(engine, await _add_app(engine, "Survey chat"))
    await _requests(engine, key, (2, "done", 1))

    tiles = await _tiles(admin)

    assert tiles["requests_per_minute"]["before"] is None
    assert tiles["answered"]["before"] is None
    assert tiles["reply_time"]["before_p95_ms"] is None


async def test_nothing_answered_yet_leaves_two_tiles_empty(admin, engine):
    key = await add_unusable_key(engine, await _add_app(engine, "Survey chat"))
    await _requests(engine, key, (1, "started", None))

    tiles = await _tiles(admin)

    assert tiles["requests_per_minute"]["value"] == pytest.approx(1 / 60)
    assert (tiles["answered"], tiles["reply_time"]) == (None, None)


@pytest.mark.parametrize(
    "timeframe, minutes", [("hour", 60), ("day", 1440), ("3-days", 4320), ("week", 10080), ("month", 43200)]
)
async def test_the_period_before_is_just_as_long(admin, engine, timeframe, minutes):
    key = await add_unusable_key(engine, await _add_app(engine, "Survey chat"))
    # Just inside each end of both periods, and just past the older one.
    await _requests(engine, key, *[(ago, "done", 1) for ago in (1, minutes - 1, minutes + 1, 2 * minutes - 1)])
    await _requests(engine, key, (2 * minutes + 1, "done", 1))

    per_minute = (await _tiles(admin, timeframe=timeframe))["requests_per_minute"]

    assert (per_minute["value"], per_minute["before"]) == (pytest.approx(2 / minutes), pytest.approx(2 / minutes))


async def test_a_request_of_this_very_moment_and_the_first_one_are_in_the_trend(admin, engine):
    key = await add_unusable_key(engine, await _add_app(engine, "Survey chat"))
    await _requests(engine, key, (0, "done", 1), (60, "done", 1))

    per_minute = (await _tiles(admin))["requests_per_minute"]

    assert per_minute["trend"] == pytest.approx([0.2, *[0] * 10, 0.2])
    assert per_minute["value"] == pytest.approx(2 / 60)


async def test_custom_tiles_count_whole_days_and_today_only_up_to_now(admin, engine):
    key = await add_unusable_key(engine, await _add_app(engine, "Survey chat"))
    hour = 60
    # NOW is noon. Today so far is 12 hours, so before it come the 12 hours from 12:00 to midnight yesterday.
    await _requests(engine, key, *[(hours * hour, "done", 1) for hours in (1, 13, 25, 37)])
    today = NOW.date()

    so_far = (await _tiles(admin, timeframe="custom", **{"from": str(today), "to": str(today)}))["requests_per_minute"]
    yesterday = str(today - timedelta(days=1))
    whole_day = (await _tiles(admin, timeframe="custom", **{"from": yesterday, "to": yesterday}))["requests_per_minute"]

    assert (so_far["value"], so_far["before"]) == (pytest.approx(1 / 720), pytest.approx(1 / 720))
    # All of yesterday holds the ones 13 and 25 hours ago, and the day before it the one 37 hours ago.
    assert (whole_day["value"], whole_day["before"]) == (pytest.approx(2 / 1440), pytest.approx(1 / 1440))


async def _budget(engine, app_id, provider, monthly, *months):
    """A budget with these months, each (days ago it began, spent)."""
    async with engine.begin() as conn:
        provider_id = await save_provider(conn, provider)
    budget_id = await run_sql(
        engine,
        "INSERT INTO budgets (app_id, ai_provider_id, monthly_amount) VALUES (:a, :p, :m) RETURNING id",
        a=app_id,
        p=provider_id,
        m=monthly,
    )
    for days, spent in months:
        await run_sql(
            engine,
            "INSERT INTO budget_months (budget_id, month_starts_on, added_amount, spent_amount)"
            " VALUES (:b, :day, :m, :spent)",
            b=budget_id,
            day=NOW.date() - timedelta(days=days),
            m=monthly,
            spent=Decimal(spent),
        )


async def test_spent_this_month_is_each_budgets_newest_month(admin, engine):
    survey = await _add_app(engine, "Survey chat")
    await _budget(engine, survey, "acme", 100, (40, "70"), (10, "12.5"))
    await _budget(engine, survey, "globex", 50, (10, "0.000000125"))
    await _budget(engine, await _add_app(engine, "Help desk"), "acme", 10, (5, "1"))
    # A deleted app has no current month.
    await _budget(engine, await _add_app(engine, "Old bot", deleted=True), "acme", 500, (5, "300"))

    for timeframe in ("hour", "month"):
        assert (await _tiles(admin, timeframe=timeframe))["spent"] == {"amount": "13.500000125", "budget": "160.00"}

    listed = (await admin.get("/api/apps")).json()["apps"]
    assert sum(Decimal(app["spent"]) for app in listed if app["status"] != "deleted") == Decimal("13.500000125")


async def test_spent_this_month_starts_over_on_a_budgets_top_up_day(admin, engine):
    # Its month is over, and no page or request has brought it up to date yet.
    survey = await _add_app(engine, "Survey chat")
    await _budget(engine, survey, "acme", 100, (40, "70"))

    assert (await _tiles(admin))["spent"] == {"amount": "0.00", "budget": "100.00"}


async def test_the_price_list_is_named(admin):
    assert (await _map(admin))["price_list"] == "real"
