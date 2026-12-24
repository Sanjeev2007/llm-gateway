"""Tasks 43, 133 and 134: the two addresses the Audit page reads. Admins only, filtered and searched, 50 at a time."""
from datetime import datetime, timedelta

import pytest
from sqlalchemy import text

from app.core.db import create_session_factory
from app.core.errors import provider_label
from app.models import ACTIONS, provider_id
from app.services.audit import add_audit_record
from tests.helpers import another_browser, running_gateway, set_person, sign_up, user_id


def local(day, hour=12, minute=0, second=0, microsecond=0):
    """A moment in December 2026 on the gateway's own clock."""
    return datetime(2026, 12, day, hour, minute, second, microsecond).astimezone()


NOW = local(23, 23, 59, 59, 999999)


class StoppedClock:
    time = NOW

    def now(self) -> datetime:
        return self.time


@pytest.fixture
async def client(engine):
    """Raj, the first account and so the admin, is logged in. His gateway's clock stands still, at NOW."""
    async with running_gateway() as running:
        running.app.state.clock = StoppedClock()
        await sign_up(running)
        yield running


async def add(engine, *records):
    """Records as (who, action, person, when), saved in this order. Whoever isn't there yet is added first."""
    async with create_session_factory(engine)() as session, session.begin():
        for name in {name for who, _, person, _ in records for name in (who, person) if name}:
            await session.execute(
                text(
                    "INSERT INTO dashboard_users (username, email, password_hash, role, status)"
                    " VALUES (:name, :name || '@example.com', 'x', 'viewer', 'approved') ON CONFLICT DO NOTHING"
                ),
                {"name": name},
            )
        for who, action, person, when in records:
            add_audit_record(
                session, done_by_id=user_id(who) if who else None, action=action, done_to_id=user_id(person), when=when
            )
            await session.flush()


async def people_listed(client, **filters):
    """The person of each record listed, newest first, read from the sentence "Removed <person>"."""
    answer = await client.get("/api/audit", params=filters)
    assert answer.status_code == 200, answer.text
    body = answer.json()
    listed = [record["what"].removeprefix("Removed ") for record in body["records"]]
    assert body["total"] == len(listed)
    return listed


def removed(who, person, when):
    return (who, "person_removed", person, when)


async def test_a_record_is_listed_with_who_what_when_and_both_values(client, engine):
    async with another_browser(client) as mia:
        await sign_up(mia, "mia", "mia@example.com")
    async with create_session_factory(engine)() as session, session.begin():
        add_audit_record(
            session, done_by_id=1, action="role_changed", when=local(23, 10), done_to_id=2,
            old_value="viewer", new_value="admin",
        )
    body = (await client.get("/api/audit")).json()
    assert body["total"] == 1
    record = body["records"][0]
    assert datetime.fromisoformat(record.pop("when")) == local(23, 10)
    assert record == {"id": 1, "who": "Raj", "kind": "Person", "what": "mia's role", "from": "viewer", "to": "admin"}


async def test_who_narrows_to_one_name_or_to_the_gateway(client, engine):
    await add(
        engine,
        removed("Raj", "a", local(20)),
        removed("tom", "b", local(20)),
        removed(None, "c", local(20)),
    )
    assert await people_listed(client) == ["c", "b", "a"]
    assert await people_listed(client, who="tom") == ["b"]
    assert await people_listed(client, who="") == ["c"]
    assert (await client.get("/api/audit", params={"who": ""})).json()["records"][0]["who"] is None


async def test_kind_keeps_the_actions_of_that_kind(client, engine):
    await add(engine, removed("Raj", "a", local(20)))
    async with create_session_factory(engine)() as session, session.begin():
        add_audit_record(
            session, done_by_id=None, action="provider_found_down", ai_provider_id=provider_id("openai"),
            when=local(20),
        )
    assert await people_listed(client, kind="Person") == ["a"]
    outages = (await client.get("/api/audit", params={"kind": "Outage switch"})).json()["records"]
    assert [record["what"] for record in outages] == ["OpenAI found down"]


def custom(first_day, last_day):
    return {"timeframe": "custom", "from": first_day, "to": last_day}


@pytest.mark.parametrize(
    "asked, listed",
    [
        ({}, ["30 minutes", "2 hours", "2 days", "5 days"]),  # without a timeframe: the last week
        ({"timeframe": "hour"}, ["30 minutes"]),
        ({"timeframe": "day"}, ["30 minutes", "2 hours"]),
        ({"timeframe": "3-days"}, ["30 minutes", "2 hours", "2 days"]),
        ({"timeframe": "week"}, ["30 minutes", "2 hours", "2 days", "5 days"]),
        ({"timeframe": "month"}, ["30 minutes", "2 hours", "2 days", "5 days", "20 days"]),
        (custom("2026-11-01", "2026-11-30"), ["40 days"]),
    ],
)
async def test_each_timeframe_lists_only_what_happened_in_it(client, engine, asked, listed):
    ages = {
        "40 days": timedelta(days=40), "20 days": timedelta(days=20), "5 days": timedelta(days=5),
        "2 days": timedelta(days=2), "2 hours": timedelta(hours=2), "30 minutes": timedelta(minutes=30),
    }
    await add(engine, *[removed("Raj", name, NOW - age) for name, age in ages.items()])
    assert await people_listed(client, **asked) == listed


@pytest.mark.parametrize(
    "first_day, last_day, listed",
    [("2026-12-21", "2026-12-21", ["last", "first"]), ("2026-12-20", "2026-12-22", ["after", "last", "first", "before"])],
)
async def test_both_days_count_fully_on_the_gateways_clock(client, engine, first_day, last_day, listed):
    await add(
        engine,
        removed("Raj", "before", local(20, 23, 59, 59, 999999)),
        removed("Raj", "first", local(21, 0)),
        removed("Raj", "last", local(21, 23, 59, 59, 999999)),
        removed("Raj", "after", local(22, 0)),
    )
    assert await people_listed(client, **custom(first_day, last_day)) == listed


async def test_filters_narrow_together_with_the_timeframe(client, engine):
    await add(
        engine,
        removed("Raj", "a", local(20)),
        removed("Raj", "b", local(21)),
        removed("tom", "c", local(21)),
    )
    filters = {"who": "Raj", "kind": "Person"} | custom("2026-12-21", "2026-12-21")
    assert await people_listed(client, **filters) == ["b"]


async def test_load_more_neither_shifts_nor_repeats_when_the_timeframe_has_moved_on(client, engine):
    week_ago = NOW - timedelta(days=7)
    await add(engine, *[removed("Raj", str(n), week_ago + timedelta(minutes=n)) for n in range(60)])
    first = (await client.get("/api/audit")).json()
    client.app.state.clock.time = NOW + timedelta(minutes=5)  # the 5 oldest are now over a week old
    await add(engine, removed("Raj", "new", NOW + timedelta(minutes=4)))
    second = (await client.get("/api/audit", params={"before": first["records"][-1]["id"]})).json()
    listed = [record["what"].removeprefix("Removed ") for record in first["records"] + second["records"]]
    assert listed == [str(n) for n in reversed(range(5, 60))]


async def test_50_come_first_and_the_rest_follow_while_new_records_arrive(client, engine):
    start = local(20, 8)
    await add(engine, *[removed("Raj", str(n), start + timedelta(minutes=n)) for n in range(130)])
    await add(engine, removed("tom", "not Raj's", start))

    async def page(**params):
        body = (await client.get("/api/audit", params={"who": "Raj"} | params)).json()
        return body["records"], body["total"], body["more"]

    first, total, more = await page()
    assert (len(first), total, more) == (50, 130, True)
    await add(engine, removed("Raj", "new", local(21)))
    second, total, more = await page(before=first[-1]["id"])
    assert (total, more) == (131, True)  # everything that matches, not only what comes after `before`
    third, _, more = await page(before=second[-1]["id"])
    assert not more
    listed = [record["what"].removeprefix("Removed ") for record in first + second + third]
    assert listed == [str(n) for n in reversed(range(130))]


async def insert(engine, table, **values):
    """A row written straight into a table, past the checks on what may be typed. Gives its id."""
    columns, places = ", ".join(values), ", ".join(f":{column}" for column in values)
    async with engine.begin() as conn:
        return await conn.scalar(text(f"INSERT INTO {table} ({columns}) VALUES ({places}) RETURNING id"), values)


async def add_about(engine, action, *, done_by_id=1, when=NOW, **about):
    async with create_session_factory(engine)() as session, session.begin():
        add_audit_record(session, done_by_id=done_by_id, action=action, when=when, **about)


async def said(client, **asked):
    """The sentences listed, newest first, and the total."""
    answer = await client.get("/api/audit", params=asked)
    assert answer.status_code == 200, answer.text
    return [record["what"] for record in answer.json()["records"]], answer.json()["total"]


async def test_every_sentence_is_its_template_filled_in_and_the_search_finds_it(client, engine):
    """All 23 actions, about names that look like templates and like the signs of a search."""
    person, app, developer = "{app}%_\\", "O'Neil's {bot} 100%_\\ {0}", "{email} Zoë }{"
    email, made = "a_b%{}@example.com", datetime(2026, 12, 3, 9, 5).astimezone()
    person_id = await insert(
        engine, "dashboard_users", username=person, email="odd@example.com", password_hash="x", role="viewer",
        status="approved",
    )
    app_id = await insert(engine, "apps", name=app)
    about = {
        "done_to_id": person_id,
        "app_id": app_id,
        "developer_id": await insert(engine, "developers", name=developer, email=email),
        "gateway_key_id": await insert(engine, "gateway_keys", app_id=app_id, encrypted_key="x", created_at=made),
    }
    sentences = []
    for number, (action, (_, template)) in enumerate(ACTIONS.items()):
        provider = ("openai", "anthropic", "northwind")[number % 3]
        await add_about(engine, action, ai_provider_id=provider_id(provider), **about)
        sentences.insert(0, template.format(
            person=person, app=app, provider=provider_label(provider), developer=developer, email=email,
            made="3 Dec 2026, 09:05",
        ))

    assert await said(client) == (sentences, 23)
    for sentence in sentences:
        holding = [other for other in sentences if sentence.lower() in other.lower()]
        assert await said(client, search=sentence.upper()) == (holding, len(holding)), sentence


async def test_the_time_a_key_was_made_is_on_the_gateways_clock_in_summer_and_winter(client, engine, monkeypatch):
    monkeypatch.setenv("TZ", "Europe/London")  # which the database's own time zone isn't
    app_id = await insert(engine, "apps", name="Pilot")
    for made in ("2026-07-02T23:05:00+00:00", "2026-01-03T09:05:00+00:00"):
        key_id = await insert(
            engine, "gateway_keys", app_id=app_id, encrypted_key="x", created_at=datetime.fromisoformat(made),
            is_cancelled=True,
        )
        await add_about(engine, "key_looked_at", app_id=app_id, gateway_key_id=key_id)
    summer, winter = "(made 3 Jul 2026, 00:05)", "(made 3 Jan 2026, 09:05)"
    assert await said(client) == ([f"Pilot's key looked at {winter}", f"Pilot's key looked at {summer}"], 2)
    assert await said(client, search=summer) == ([f"Pilot's key looked at {summer}"], 1)


async def test_search_narrows_together_with_who_kind_and_the_timeframe(client, engine):
    await add(engine, removed("tom", "Marked Downey", NOW))
    openai, anthropic = provider_id("openai"), provider_id("anthropic")
    await add_about(engine, "provider_marked_down", ai_provider_id=openai, when=NOW - timedelta(days=2))
    await add_about(engine, "provider_marked_down", ai_provider_id=anthropic, done_by_id=user_id("tom"))
    await add_about(engine, "provider_marked_up", ai_provider_id=anthropic)

    down = ["Anthropic marked down", "OpenAI marked down"]
    assert await said(client, search="  MARKED down ") == ([*down, "Removed Marked Downey"], 3)
    assert await said(client, search="marked down", kind="Outage switch") == (down, 2)
    assert await said(client, search="marked down", who="tom") == ([down[0], "Removed Marked Downey"], 2)
    assert await said(client, search="marked down", timeframe="day", kind="Outage switch") == (down[:1], 1)
    assert await said(client, search="openai") == (down[1:], 1)
    assert await said(client, search="nothing like this") == ([], 0)
    assert (await said(client, search="   "))[1] == 4  # only spaces: no search


async def test_search_looks_only_in_the_sentence(client, engine):
    """Not in who did it, the kind or the two values, which have their own columns."""
    await add(engine, removed("tom", "mia", NOW))
    await add_about(engine, "fake_mode_changed", old_value="slow", new_value="error")
    for elsewhere in ("tom", "Raj", "Fake provider", "slow", "error", "fake_mode_changed"):
        assert await said(client, search=elsewhere) == ([], 0), elsewhere


@pytest.mark.parametrize("sign, name", [("%", "100% sure"), ("_", "a_b"), ("\\", "back\\slash"), ("{", "{person}")])
async def test_a_sign_typed_into_the_search_is_only_itself(client, engine, sign, name):
    for app in ("Plain", name):
        await add_about(engine, "app_added", app_id=await insert(engine, "apps", name=app))
    assert await said(client, search=sign) == ([f"Added {name}"], 1)


async def test_search_finds_entries_past_the_first_50_and_load_more_follows_it(client, engine):
    start = local(20, 8)
    await add(engine, *[removed("Raj", f"sam{n}", start + timedelta(minutes=n)) for n in range(60)])
    await add(engine, *[removed("Raj", f"tom{n}", start + timedelta(hours=2, minutes=n)) for n in range(50)])
    first = (await client.get("/api/audit", params={"search": "sam"})).json()
    assert (len(first["records"]), first["total"]) == (50, 60)
    second, total = await said(client, search="sam", before=first["records"][-1]["id"])
    assert (second, total) == ([f"Removed sam{n}" for n in reversed(range(10))], 60)


async def test_a_search_of_over_254_characters_is_refused(client):
    assert (await client.get("/api/audit", params={"search": "x" * 254})).status_code == 200
    answer = await client.get("/api/audit", params={"search": "x" * 255})
    assert (answer.status_code, answer.json()["error"]["type"]) == (400, "bad_request")


@pytest.mark.parametrize("entries, more", [(50, False), (51, True)])
async def test_more_is_said_only_when_something_follows(client, engine, entries, more):
    await add(engine, *[removed("Raj", str(n), local(20)) for n in range(entries)])
    body = (await client.get("/api/audit")).json()
    assert (len(body["records"]), body["more"]) == (50, more)


async def test_filter_choices_are_the_names_in_the_audit_and_the_kinds(client, engine):
    kinds = ["Person", "App", "Key", "Key looked at", "Developer", "Budget", "Outage switch", "Fake provider"]
    assert (await client.get("/api/audit/filters")).json() == {"who": [], "kinds": kinds, "gateway": False}
    await add(engine, removed("tom", "a", local(20)), removed("Raj", "b", local(20)), removed("tom", "c", local(20)))
    assert (await client.get("/api/audit/filters")).json() == {
        "who": ["Raj", "tom"], "kinds": kinds, "gateway": False,
    }
    await add(engine, removed(None, "d", local(20)))
    assert (await client.get("/api/audit/filters")).json()["gateway"] is True


@pytest.mark.parametrize(
    "filters",
    [{"from": "20 Dec"}, {"to": "2026-13-01"}, {"kind": "Nonsense"}, {"before": "x"}, {"before": 2**31},
     {"before": 0}, {"before": -3000000000}, {"from": "0001-01-01"}, {"to": "9999-12-31"}, {"timeframe": "year"},
     {"timeframe": "custom"}, {"timeframe": "custom", "from": "2026-12-21"}, custom("2026-12-21", "2026-12-20")],
)
async def test_a_wrong_filter_is_refused(client, filters):
    answer = await client.get("/api/audit", params=filters)
    assert (answer.status_code, answer.json()["error"]["type"]) == (400, "bad_request")


@pytest.mark.parametrize("path", ["/api/audit", "/api/audit/filters"])
async def test_a_viewer_is_refused(client, engine, path):
    client.cookies.clear()
    await sign_up(client, "Mia", "mia@example.com")
    await set_person(engine, "Mia", "status", "approved")
    answer = await client.get(path)
    assert (answer.status_code, answer.json()["error"]["type"]) == (403, "not_allowed")
