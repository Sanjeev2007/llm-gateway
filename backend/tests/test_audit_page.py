"""Tasks 43 and 133: the two addresses the Audit page reads. Admins only, filtered, 50 at a time."""
from datetime import datetime, timedelta

import pytest
from sqlalchemy import text

from app.core.db import create_session_factory
from app.models import provider_id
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

    async def page(**more):
        body = (await client.get("/api/audit", params={"who": "Raj"} | more)).json()
        return body["records"], body["total"]

    first, total = await page()
    assert (len(first), total) == (50, 130)
    await add(engine, removed("Raj", "new", local(21)))
    second, total = await page(before=first[-1]["id"])
    assert total == 131  # everything that matches, not only what comes after `before`
    third, _ = await page(before=second[-1]["id"])
    listed = [record["what"].removeprefix("Removed ") for record in first + second + third]
    assert listed == [str(n) for n in reversed(range(130))]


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
