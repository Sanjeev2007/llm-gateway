"""Task 65: the Requests page's list: every request, newest first, 50 at a time."""
from datetime import UTC, datetime, timedelta
from decimal import Decimal
import json

import pytest
from sqlalchemy import event, text

from app.core.db import create_session_factory
from app.models import Request, RequestAttempt
from app.services.request_queries import matches_search, request_rows
from tests.helpers import make_settings, running_gateway, save_provider, send, sign_up

SENT_AT = datetime(2026, 12, 23, 10, 0, tzinfo=UTC)


@pytest.fixture
async def client(engine):
    """Raj, the first account and so the admin, is logged in."""
    async with running_gateway() as running:
        await sign_up(running)
        yield running


def prompt_for(model):
    return json.dumps({"model": model, "messages": [{"role": "user", "content": "Hi"}]})


def attempt(provider, **fields):
    """A finished try at this provider."""
    values = {
        "model_name": {"openai": "gpt-6-luna", "anthropic": "claude-haiku-5-5", "northwind": "northwind-1"}[provider],
        "input_tokens": 100,
        "output_tokens": 20,
        "input_price_per_million": Decimal("0.10"),
        "output_price_per_million": Decimal("0.40"),
        "real_cost": Decimal("0.000018"),
        "created_at": SENT_AT,
        "ended_at": SENT_AT + timedelta(seconds=1),
    }
    return {"provider": provider} | values | fields


async def add_request(engine, request_code, *attempts, **fields):
    """A saved request and its attempts, put straight into the database."""
    values = {"status": "done", "prompt": prompt_for("northwind-1"), "created_at": SENT_AT} | fields
    async with create_session_factory(engine)() as session, session.begin():
        request = Request(request_code=request_code, **values)
        session.add(request)
        await session.flush()
        for attempt_fields in attempts:
            fields = dict(attempt_fields)
            provider_id = await save_provider(session, fields.pop("provider"))
            session.add(RequestAttempt(request_id=request.id, ai_provider_id=provider_id, **fields))
            await session.flush()  # in this order, so their ids are too


async def listed(client, **query):
    answer = await client.get("/api/requests", params=query)
    assert answer.status_code == 200, answer.text
    return answer.json()


# Each request and its app, with its attempts added up: what the list must show.
IN_DATABASE = """
    SELECT r.request_code, r.status, r.status_reason, r.created_at, r.replied_at, a.name, a.is_deleted,
           sum(t.input_tokens) AS tokens_in, sum(t.output_tokens) AS tokens_out,
           sum(t.real_cost) AS real_cost, sum(t.demo_cost) AS demo_cost
    FROM requests r
    LEFT JOIN gateway_keys k ON k.id = r.gateway_key_id
    LEFT JOIN apps a ON a.id = k.app_id
    LEFT JOIN request_attempts t ON t.request_id = r.id
    GROUP BY r.id, a.id
    ORDER BY r.created_at DESC, r.request_code DESC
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
        assert row["request_id"] == record.request_code
        assert (row["status"], row["reason"]) == (record.status, record.status_reason)
        assert row["app"] == (None if record.name is None else {"name": record.name, "deleted": record.is_deleted})
        assert (row["tokens_in"], row["tokens_out"]) == (record.tokens_in, record.tokens_out)
        assert row["demo_cost"] is record.demo_cost is None
        assert row["real_cost"] is None if record.real_cost is None else Decimal(row["real_cost"]) == record.real_cost
        assert datetime.fromisoformat(row["sent_at"]) == record.created_at
        if record.replied_at is None:
            assert row["took_ms"] is None
        else:
            assert row["took_ms"] == round((record.replied_at - record.created_at).total_seconds() * 1000)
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
        await conn.execute(text("UPDATE apps SET name = 'Old survey', is_deleted = true"))
    [row] = (await listed(client))["requests"]
    assert row["app"] == {"name": "Old survey", "deleted": True}


async def test_costs_are_sent_as_text_with_every_decimal(client, engine):
    await add_request(engine, "a", attempt("northwind", real_cost=Decimal("0.0000001"), demo_cost=Decimal(50)))
    [row] = (await listed(client))["requests"]
    assert (row["real_cost"], row["demo_cost"]) == ("0.0000001", "50.00")


async def test_a_request_with_two_attempts_adds_them_up(client, engine):
    await add_request(
        engine,
        "a",
        attempt("openai", is_failed=True, demo_cost=Decimal("0.009")),
        attempt(
            "anthropic",
            input_tokens=200,
            output_tokens=40,
            real_cost=Decimal("0.000036"),
            demo_cost=Decimal("0.018"),
        ),
        prompt=prompt_for("gpt-6-luna"),
    )
    [row] = (await listed(client))["requests"]
    assert (row["tokens_in"], row["tokens_out"]) == (300, 60)
    assert (row["real_cost"], row["demo_cost"]) == ("0.000054", "0.027")


@pytest.mark.parametrize(
    "asked, providers, backup",
    [
        ("gpt-6-luna", ["anthropic"], True),
        (" gpt-6-luna ", ["anthropic"], True),  # the gateway takes a model's name with spaces around it
        ("gpt-6-luna", ["openai"], False),
        ("gpt-6-luna", ["openai", "anthropic"], True),  # the last provider tried is the one that answered
        ("claude-haiku-5-5", ["openai", "anthropic"], False),
        ("a-model-since-removed", ["anthropic"], False),
        (5, ["anthropic"], False),
    ],
)
async def test_backup_is_marked_when_another_provider_answered(client, engine, asked, providers, backup):
    await add_request(engine, "a", *(attempt(provider) for provider in providers), prompt=prompt_for(asked))
    [row] = (await listed(client))["requests"]
    assert row["backup"] is backup


async def test_a_failed_try_at_the_backup_has_no_model_and_is_still_marked(client, engine):
    failed = attempt("anthropic", model_name=None, is_failed=True, error_message="500 server error")
    await add_request(engine, "a", failed, status="failed", prompt=prompt_for("gpt-6-luna"))
    [row] = (await listed(client))["requests"]
    assert row["backup"] is True


# JSON the gateway's own reader takes and PostgreSQL's doesn't.
ONLY_PYTHON_READS = {
    "nan": '{"model": "gpt-6-luna", "temperature": NaN}',
    "zero-byte": '{"model": "gpt-6-luna", "content": "\\u0000"}',
    "half-an-emoji": '{"model": "gpt-6-luna", "content": "cut off \\ud83d"}',
    "bom": '\ufeff{"model": " gpt-6-luna "}',
}


@pytest.mark.parametrize(
    "prompt",
    ["not json", "", '["gpt-6-luna"]', "[" * 100_000, *ONLY_PYTHON_READS.values()],  # "[": deeper than PostgreSQL reads
    ids=["not-json", "empty", "a-list", "deeply-nested", *ONLY_PYTHON_READS],
)
async def test_no_prompt_of_a_refused_request_can_break_the_list(client, engine, prompt):
    await add_request(engine, "a", status="refused", prompt=prompt)
    [row] = (await listed(client))["requests"]
    assert row["backup"] is False


@pytest.mark.parametrize("prompt", ONLY_PYTHON_READS.values(), ids=ONLY_PYTHON_READS)
async def test_backup_is_marked_for_a_prompt_only_the_gateway_can_read(client, engine, prompt):
    await add_request(engine, "a", attempt("anthropic"), prompt=prompt)
    [row] = (await listed(client))["requests"]
    assert row["backup"] is True
    assert (await client.get("/api/requests/a")).json()["backup"] is True


@pytest.mark.parametrize(
    "prompt",
    ["not json", '["gpt-6-luna"]', '{"model": 5, "temperature": NaN}', '{"temperature": NaN}'],
    ids=["not-json", "a-list", "a-number", "no-model"],
)
async def test_no_mark_when_the_model_cannot_be_told(client, engine, prompt):
    await add_request(engine, "a", attempt("anthropic"), prompt=prompt)
    [row] = (await listed(client))["requests"]
    assert row["backup"] is False


async def test_the_list_reads_a_prompt_only_when_postgresql_cannot(engine):
    await add_request(engine, "readable", attempt("anthropic"))
    await add_request(engine, "unreadable", attempt("anthropic"), prompt=ONLY_PYTHON_READS["nan"])
    await add_request(engine, "refused", prompt="not json", status="refused")
    async with engine.connect() as conn:
        read = {row.request_code: row.unread_prompt for row in await conn.execute(request_rows())}
    assert read == {"readable": None, "unreadable": ONLY_PYTHON_READS["nan"], "refused": None}


async def test_with_the_demo_list_the_answer_says_so_and_gives_both_costs(engine, app_key):
    async with running_gateway(make_settings(price_list="demo")) as client:
        await sign_up(client)
        await send(client, app_key)
        body = await listed(client)
    assert body["price_list"] == "demo"
    [row] = body["requests"]
    assert Decimal(row["demo_cost"]) > Decimal(row["real_cost"]) > 0


async def test_load_more_skips_and_repeats_nothing_when_requests_arrive_or_share_a_time(client, engine):
    # Three at each moment, so pages end inside a group of equal times. The last ones are saved first.
    for number in reversed(range(120)):
        await add_request(engine, f"r{number:03}", created_at=SENT_AT + timedelta(seconds=number // 3))
    pages = [await listed(client)]
    await add_request(engine, "arrived", created_at=SENT_AT + timedelta(hours=1))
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


@pytest.mark.parametrize("before", ["nothing", "\x00", "a\x00"])
async def test_load_more_from_a_request_that_does_not_exist_is_refused(client, engine, before):
    await add_request(engine, "a")
    answer = await client.get("/api/requests", params={"before": before})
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

    await add_request(engine, "a", attempt("northwind"))
    for_one = await queries_to_list()
    for number in range(20):
        await add_request(engine, f"b{number}", attempt("northwind"))
    assert await queries_to_list() == for_one


async def test_only_someone_logged_in_sees_the_requests(client):
    client.cookies.clear()
    assert (await client.get("/api/requests")).status_code == 401


def said(content, **written):
    """The body an app sends with this message. `written` says how its JSON is written."""
    return json.dumps({"model": "northwind-1", "messages": [{"role": "user", "content": content}]}, **written)


async def found(client, search, **query):
    return [row["request_id"] for row in (await listed(client, search=search, **query))["requests"]]


async def test_an_id_gives_that_request_alone_also_as_copied_with_capitals_and_spaces(client, engine):
    code = "survey-chat_20261221_101500_8f3k"
    await add_request(engine, code)
    await add_request(engine, "quotes-it", prompt=said(f"What happened to {code}?"), reply=code)
    assert await found(client, code) == [code]
    assert await found(client, f"  {code.upper()}\t ") == [code]


async def test_a_part_of_an_id_and_an_id_no_request_has_are_looked_for_in_the_messages_only(client, engine):
    code = "survey-chat_20261221_101500_8f3k"
    await add_request(engine, code, reply="Compare survey-chat_20261221_101500_zzzz")
    await add_request(engine, "quotes-it", prompt=said("101500_8f3k"))
    assert await found(client, "101500_8f3k") == ["quotes-it"]
    assert await found(client, "survey-chat_20261221_101500_zzzz") == [code]


async def test_any_part_of_the_input_or_the_reply_finds_its_request_whatever_the_capitals(client, engine):
    await add_request(engine, "b-asked", prompt=said("About ONCOLOGY dosing"))
    await add_request(engine, "a-answered", reply="Mostly oncologists.")
    await add_request(engine, "neither", reply="Cardiology.")
    assert await found(client, "Oncolog") == ["b-asked", "a-answered"]


# Some apps send é and ₹ as they are, and some as codes (\u00e9). A quote and a line break are always written
# in code.
@pytest.mark.parametrize("as_codes", [False, True], ids=["letters", "codes"])
@pytest.mark.parametrize(
    "words", ['said "no"', "CAF", "café:", "₹450", "done 🎉", "C:\\temp", "after the break", 'é: ₹450 "']
)
async def test_what_the_requests_page_shows_of_a_message_finds_it(client, engine, words, as_codes):
    content = 'She said "no" at the café: ₹450 "done 🎉" in C:\\temp\nafter the break'
    await add_request(engine, "a", prompt=said(content, ensure_ascii=as_codes), status="refused")
    await add_request(engine, "b", prompt=said("Something else", ensure_ascii=as_codes))
    assert await found(client, words) == ["a"]


async def test_a_prompt_that_is_not_json_is_searched_as_it_is(client, engine):
    await add_request(engine, "a", status="refused", prompt='{oops, the "price" was ₹450')
    assert await found(client, 'the "price" was ₹450') == ["a"]


@pytest.mark.parametrize("words, request_code", [("0% s", "percent"), ("api_", "underscore")])
async def test_percent_and_underscore_are_plain_characters(client, engine, words, request_code):
    await add_request(engine, "percent", reply="100% sure")
    await add_request(engine, "underscore", reply="api_key")
    await add_request(engine, "neither", reply="100 sure, apiXkey")
    assert await found(client, words) == [request_code]


async def test_refused_requests_and_those_with_a_made_up_key_are_found(client, app_key):
    await send(client, "gw_made_up", "Zebra stripes")
    await send(client, app_key, "Zebra crossing", model="gpt-6-luna")  # no OpenAI budget
    rows = (await listed(client, search="zebra"))["requests"]
    assert [(row["status"], row["app"] is None) for row in rows] == [("refused", False), ("refused", True)]


async def test_a_search_looks_at_every_request_and_gives_50_at_a_time_newest_first(client, engine):
    await add_request(engine, "oldest", reply="needle", created_at=SENT_AT - timedelta(days=1))
    # Every second one has the word: 60 of 120.
    for number in range(120):
        reply = "zebra" if number % 2 else "horse"
        await add_request(engine, f"r{number:03}", reply=reply, created_at=SENT_AT + timedelta(seconds=number))

    first = await listed(client, search="zebra")
    second = await listed(client, search="zebra", before=first["requests"][-1]["request_id"])

    assert (len(first["requests"]), first["more"], len(second["requests"]), second["more"]) == (50, True, 10, False)
    ids = [row["request_id"] for row in first["requests"] + second["requests"]]
    assert ids == [f"r{number:03}" for number in reversed(range(1, 120, 2))]
    assert await found(client, "needle") == ["oldest"]


async def test_a_search_of_the_messages_may_use_helper_processes_and_nothing_after_it_does_by_that(engine):
    async def cost_of_helpers(session):
        return await session.scalar(text("SHOW parallel_setup_cost"))

    sessions = create_session_factory(engine)
    async with sessions() as session:
        usual = await cost_of_helpers(session)
        await matches_search(session, "zebra")
        assert await cost_of_helpers(session) == "0" != usual
    async with sessions() as session:  # the same connection again
        assert await cost_of_helpers(session) == usual


async def test_a_search_that_matches_nothing_gives_an_empty_list(client, engine):
    await add_request(engine, "a", reply="Hello")
    body = await listed(client, search="goodbye")
    assert (body["requests"], body["more"]) == ([], False)


@pytest.mark.parametrize("search", ["", "   ", "\x00"], ids=["empty", "spaces", "zero-byte"])
async def test_an_empty_search_is_no_search(client, engine, search):
    await add_request(engine, "a")
    assert await found(client, search) == ["a"]


async def test_a_search_longer_than_254_characters_is_refused(client):
    assert await found(client, "x" * 254) == []
    answer = await client.get("/api/requests", params={"search": "x" * 255})
    assert answer.status_code == 400
    assert answer.json()["error"]["type"] == "bad_request"
