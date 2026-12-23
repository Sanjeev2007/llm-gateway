"""Task 65: the Requests page's list: every request, newest first, 50 at a time."""
from datetime import UTC, datetime, timedelta
from decimal import Decimal
import json

import pytest
from sqlalchemy import event, text

from app.db import create_session_factory
from app.models import Company, Part, Request
from tests.helpers import make_settings, running_gateway, send, sign_up

SENT_AT = datetime(2026, 12, 23, 10, 0, tzinfo=UTC)


@pytest.fixture
async def client(engine):
    """Raj, the first account and so the admin, is logged in."""
    async with running_gateway() as running:
        await sign_up(running)
        yield running


def prompt_for(model):
    return json.dumps({"model": model, "messages": [{"role": "user", "content": "Hi"}]})


def part(company, **fields):
    """A finished try at this company."""
    values = {
        "model": {"openai": "gpt-6-luna", "anthropic": "claude-haiku-5-5", "northwind": "northwind-1"}[company],
        "tokens_in": 100,
        "tokens_out": 20,
        "input_price": Decimal("0.10"),
        "output_price": Decimal("0.40"),
        "real_cost": Decimal("0.000018"),
        "started_at": SENT_AT,
        "ended_at": SENT_AT + timedelta(seconds=1),
    }
    return {"company": company} | values | fields


async def add_request(engine, request_id, *parts, **fields):
    """A saved request and its parts, put straight into the database."""
    values = {"status": "done", "prompt": prompt_for("northwind-1"), "sent_at": SENT_AT} | fields
    async with create_session_factory(engine)() as session, session.begin():
        for fields_of_part in parts:
            await session.merge(Company(name=fields_of_part["company"]))
        session.add(Request(request_id=request_id, **values))
        await session.flush()
        for fields_of_part in parts:
            session.add(Part(request_id=request_id, **fields_of_part))
            await session.flush()  # in this order, so their ids are too


async def listed(client, **query):
    answer = await client.get("/api/requests", params=query)
    assert answer.status_code == 200, answer.text
    return answer.json()


# Each request and its app, with its parts added up: what the list must show.
IN_DATABASE = """
    SELECT r.request_id, r.status, r.reason, r.sent_at, r.received_at, a.name, a.deleted,
           sum(p.tokens_in) AS tokens_in, sum(p.tokens_out) AS tokens_out,
           sum(p.real_cost) AS real_cost, sum(p.demo_cost) AS demo_cost
    FROM requests r
    LEFT JOIN keys k ON k.id = r.key_id
    LEFT JOIN apps a ON a.id = k.app_id
    LEFT JOIN parts p ON p.request_id = r.request_id
    GROUP BY r.request_id, a.id
    ORDER BY r.sent_at DESC, r.request_id DESC
"""


async def test_ten_mixed_requests_give_ten_rows_that_match_the_database(client, engine, app_key):
    northwind = client.app.state.providers["northwind"]
    for content in ("one", "two", "three"):
        await send(client, app_key, content)
    await send(client, "gw_made_up", "four")
    await send(client, app_key, "five", model="no-such-model")
    await send(client, app_key, "six", model="gpt-6-luna")  # no OpenAI budget
    northwind.mode = "error"
    await send(client, app_key, "seven")
    northwind.mode = "out_of_money"
    await send(client, app_key, "eight")
    northwind.mode = "normal"
    await send(client, app_key, "nine")
    await send(client, app_key, "ten")

    body = await listed(client)
    async with engine.connect() as conn:
        saved = (await conn.execute(text(IN_DATABASE))).all()

    assert body["price_list"] == "real"
    assert body["more"] is False
    assert len(body["requests"]) == len(saved) == 10
    for row, record in zip(body["requests"], saved):
        assert row["request_id"] == record.request_id
        assert (row["status"], row["reason"]) == (record.status, record.reason)
        assert row["app"] == (None if record.name is None else {"name": record.name, "deleted": record.deleted})
        assert (row["tokens_in"], row["tokens_out"]) == (record.tokens_in, record.tokens_out)
        assert row["demo_cost"] is record.demo_cost is None
        assert row["real_cost"] is None if record.real_cost is None else Decimal(row["real_cost"]) == record.real_cost
        assert datetime.fromisoformat(row["sent_at"]) == record.sent_at
        if record.received_at is None:
            assert row["took_ms"] is None
        else:
            assert row["took_ms"] == round((record.received_at - record.sent_at).total_seconds() * 1000)
        assert row["backup"] is False
    statuses = [row["status"] for row in body["requests"]]
    assert (statuses.count("done"), statuses.count("refused"), statuses.count("failed")) == (5, 3, 2)


async def test_a_made_up_key_shows_as_no_app(client, app_key):
    await send(client, "gw_made_up")
    [row] = (await listed(client))["requests"]
    assert row["app"] is None
    assert (row["status"], row["reason"]) == ("refused", "invalid key")
    assert (row["tokens_in"], row["tokens_out"], row["real_cost"], row["took_ms"]) == (None, None, None, None)


async def test_a_renamed_and_deleted_apps_old_request_shows_its_name_now_and_that_it_was_deleted(
    client, engine, app_key
):
    await send(client, app_key)
    async with engine.begin() as conn:
        await conn.execute(text("UPDATE apps SET name = 'Old survey', deleted = true"))
    [row] = (await listed(client))["requests"]
    assert row["app"] == {"name": "Old survey", "deleted": True}


async def test_costs_are_sent_as_text_with_every_decimal(client, engine):
    await add_request(engine, "a", part("northwind", real_cost=Decimal("0.0000001"), demo_cost=Decimal(50)))
    [row] = (await listed(client))["requests"]
    assert (row["real_cost"], row["demo_cost"]) == ("0.0000001", "50.00")


async def test_a_request_with_two_parts_adds_them_up(client, engine):
    await add_request(
        engine,
        "a",
        part("openai", failed=True, demo_cost=Decimal("0.009")),
        part("anthropic", tokens_in=200, tokens_out=40, real_cost=Decimal("0.000036"), demo_cost=Decimal("0.018")),
        prompt=prompt_for("gpt-6-luna"),
    )
    [row] = (await listed(client))["requests"]
    assert (row["tokens_in"], row["tokens_out"]) == (300, 60)
    assert (row["real_cost"], row["demo_cost"]) == ("0.000054", "0.027")


@pytest.mark.parametrize(
    "asked, companies, backup",
    [
        ("gpt-6-luna", ["anthropic"], True),
        (" gpt-6-luna ", ["anthropic"], True),  # the gateway takes a model's name with spaces around it
        ("gpt-6-luna", ["openai"], False),
        ("gpt-6-luna", ["openai", "anthropic"], True),  # the last company tried is the one that answered
        ("claude-haiku-5-5", ["openai", "anthropic"], False),
        ("a-model-since-removed", ["anthropic"], False),
        (5, ["anthropic"], False),
    ],
)
async def test_backup_is_marked_when_another_company_answered(client, engine, asked, companies, backup):
    await add_request(engine, "a", *(part(company) for company in companies), prompt=prompt_for(asked))
    [row] = (await listed(client))["requests"]
    assert row["backup"] is backup


async def test_a_failed_try_at_the_backup_has_no_model_and_is_still_marked(client, engine):
    failed = part("anthropic", model=None, failed=True, error="500 server error")
    await add_request(engine, "a", failed, status="failed", prompt=prompt_for("gpt-6-luna"))
    [row] = (await listed(client))["requests"]
    assert row["backup"] is True


# Valid for the gateway's own reader, not for PostgreSQL's.
ONLY_PYTHON_READS = ['{"model": "gpt-6-luna", "temperature": NaN}', '{"model": "gpt-6-luna", "content": "\\u0000"}']


@pytest.mark.parametrize(
    "prompt",
    ["not json", "", '["gpt-6-luna"]', "[" * 100_000, *ONLY_PYTHON_READS],  # the fourth: deeper than PostgreSQL reads
    ids=["not-json", "empty", "a-list", "deeply-nested", "nan", "zero-byte"],
)
async def test_no_prompt_of_a_refused_request_can_break_the_list(client, engine, prompt):
    await add_request(engine, "a", status="refused", prompt=prompt)
    [row] = (await listed(client))["requests"]
    assert row["backup"] is False


@pytest.mark.parametrize("prompt", ["not json", *ONLY_PYTHON_READS], ids=["not-json", "nan", "zero-byte"])
async def test_a_prompt_postgresql_cannot_read_gives_no_mark_rather_than_an_error(client, engine, prompt):
    await add_request(engine, "a", part("anthropic"), prompt=prompt)
    [row] = (await listed(client))["requests"]
    assert row["backup"] is False


async def test_with_the_demo_list_the_answer_says_so_and_gives_both_costs(engine, app_key):
    async with running_gateway(make_settings(price_list="demo")) as client:
        await sign_up(client)
        await send(client, app_key)
        body = await listed(client)
    assert body["price_list"] == "demo"
    [row] = body["requests"]
    assert Decimal(row["demo_cost"]) > Decimal(row["real_cost"]) > 0


async def test_load_more_skips_and_repeats_nothing_when_requests_arrive_or_share_a_time(client, engine):
    # Three at each moment, so pages end inside a group of equal times.
    for number in range(120):
        await add_request(engine, f"r{number:03}", sent_at=SENT_AT + timedelta(seconds=number // 3))
    pages = [await listed(client)]
    await add_request(engine, "arrived", sent_at=SENT_AT + timedelta(hours=1))
    while pages[-1]["more"]:
        pages.append(await listed(client, before=pages[-1]["requests"][-1]["request_id"]))

    assert [len(page["requests"]) for page in pages] == [50, 50, 20]
    ids = [row["request_id"] for page in pages for row in page["requests"]]
    assert ids == [f"r{number:03}" for number in reversed(range(120))]


async def test_exactly_one_page_has_no_more(client, engine):
    for number in range(50):
        await add_request(engine, f"r{number:03}")
    body = await listed(client)
    assert (len(body["requests"]), body["more"]) == (50, False)


async def test_load_more_from_a_request_that_does_not_exist_is_refused(client):
    answer = await client.get("/api/requests", params={"before": "nothing"})
    assert answer.status_code == 400
    assert answer.json()["error"]["type"] == "bad_request"


async def test_the_list_takes_as_many_queries_for_many_rows_as_for_one(client, engine):
    queries = []
    sync_engine = client.app.state.engine.sync_engine

    def count(*args):
        queries.append(args[2])

    async def queries_to_list():
        queries.clear()
        event.listen(sync_engine, "before_cursor_execute", count)
        await listed(client)
        event.remove(sync_engine, "before_cursor_execute", count)
        return len(queries)

    await add_request(engine, "a", part("northwind"))
    for_one = await queries_to_list()
    for number in range(20):
        await add_request(engine, f"b{number}", part("northwind"))
    assert await queries_to_list() == for_one


async def test_only_someone_logged_in_sees_the_requests(client):
    client.cookies.clear()
    assert (await client.get("/api/requests")).status_code == 401
