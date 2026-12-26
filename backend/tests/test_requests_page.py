"""Task 65: the Requests page's list: every request, newest first, 50 at a time."""
from datetime import UTC, datetime, timedelta
from decimal import Decimal
import json

import pytest
from sqlalchemy import text

from app.core.db import create_session_factory
from app.models import Request, RequestAttempt
from app.services.request_queries import matches_search, request_rows
from tests.helpers import (
    make_settings,
    queries_of,
    run_sql,
    running_gateway,
    save_key,
    save_provider,
    send,
    sign_up,
)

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
    await add_request(engine, "a", attempt("northwind"))
    for_one = len(await queries_of(client, listed))
    for number in range(20):
        await add_request(engine, f"b{number}", attempt("northwind"))
    assert len(await queries_of(client, listed)) == for_one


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


async def groups(client, by, **query):
    answer = await client.get("/api/requests/groups", params={"by": by, **query})
    assert answer.status_code == 200, answer.text
    return answer.json()


def app_counts(body):
    return [((group["app"] or {}).get("name"), group["requests"]) for group in body["groups"]]


def provider_counts(body):
    return [(group["provider"], group["requests"]) for group in body["groups"]]


async def add_app(engine, name, *developers, deleted=False):
    """An app with a key and these developers, given as (name, email). Gives its id and the key's."""
    app_id = await run_sql(
        engine, "INSERT INTO apps (name, is_deleted) VALUES (:name, :deleted) RETURNING id", name=name, deleted=deleted
    )
    for developer, email in developers:
        developer_id = await run_sql(
            engine, "INSERT INTO developers (name, email) VALUES (:name, :email) RETURNING id", name=developer, email=email
        )
        await run_sql(
            engine,
            "INSERT INTO app_developers (app_id, developer_id) VALUES (:app, :developer)",
            app=app_id,
            developer=developer_id,
        )
    return app_id, await save_key(engine, app_id, f"gw_{name}")


@pytest.fixture
async def two_apps(client, engine, key_secret):
    """Surveys (Raj's, three requests: one at OpenAI then Anthropic, one refused), the deleted Pilot (Mia's, one at
    OpenAI) and two requests with a made-up key."""
    surveys, surveys_key = await add_app(engine, "Surveys", ("Raj Iyer", "raj@example.com"))
    pilot, pilot_key = await add_app(engine, "Pilot", ("Mia Roy", "mia@acme.test"), deleted=True)
    await add_request(engine, "s1", attempt("openai"), gateway_key_id=surveys_key, reply="zebra")
    await add_request(
        engine, "s2", attempt("openai", is_failed=True), attempt("anthropic"), gateway_key_id=surveys_key
    )
    await add_request(engine, "s3", status="refused", gateway_key_id=surveys_key, reply="zebra")
    await add_request(engine, "p1", attempt("openai"), gateway_key_id=pilot_key)
    await add_request(engine, "u1", status="refused")
    await add_request(engine, "u2", status="refused", prompt=said("zebra"))
    return surveys, pilot


async def test_the_groups_by_app_add_up_to_all_requests_the_most_first(client, two_apps):
    surveys, pilot = two_apps
    body = await groups(client, "app")
    assert app_counts(body) == [("Surveys", 3), (None, 2), ("Pilot", 1)]
    assert body["groups"][0]["app"] == {"id": surveys, "name": "Surveys", "deleted": False}
    assert body["groups"][2]["app"] == {"id": pilot, "name": "Pilot", "deleted": True}
    assert body["more"] is False and body["price_list"] == "real"


async def test_the_groups_by_provider_go_by_the_one_tried_last(client, two_apps):
    body = await groups(client, "provider")
    assert provider_counts(body) == [(None, 3), ("openai", 2), ("anthropic", 1)]


async def test_a_group_opens_to_its_own_requests(client, two_apps):
    surveys, _ = two_apps

    async def ids(**group):
        return [row["request_id"] for row in (await listed(client, **group))["requests"]]

    assert await ids(app=surveys) == ["s3", "s2", "s1"]
    assert await ids(app="none") == ["u2", "u1"]
    assert await ids(provider="openai") == ["s1", "p1"]
    assert await ids(provider="anthropic") == ["s2"]
    assert await ids(provider="none") == ["u2", "u1", "s3"]
    assert await ids(app=surveys, search="zebra") == ["s3", "s1"]


async def test_a_search_counts_inside_the_groups_and_leaves_out_those_without_a_match(client, two_apps):
    assert app_counts(await groups(client, "app", search="zebra")) == [("Surveys", 2), (None, 1)]
    assert provider_counts(await groups(client, "provider", search="zebra")) == [(None, 2), ("openai", 1)]
    assert app_counts(await groups(client, "app", search="s2")) == [("Surveys", 1)]  # an ID
    assert (await groups(client, "app", search="giraffe"))["groups"] == []


@pytest.mark.parametrize(
    "search, request_codes",
    [
        ("app:surv", ["s3", "s2", "s1"]),
        ("App: PILOT", ["p1"]),  # a deleted app too
        ("developer:raj", ["s3", "s2", "s1"]),
        ("Developer:acme.test", ["p1"]),  # by email
        ('developer:"mia roy"', ["p1"]),
        ("developer:raj app:pilot", []),  # both
        ("developer:raj app:surveys zebra", ["s3", "s1"]),
        ("developer:nobody", []),
        ("app:unknown", []),  # a made-up key has no app
    ],
)
async def test_app_and_developer_search_by_the_app_a_request_came_from(client, two_apps, search, request_codes):
    assert await found(client, search) == request_codes
    assert sum(count for _, count in app_counts(await groups(client, "app", search=search))) == len(request_codes)


@pytest.mark.parametrize(
    "search, request_codes",
    [
        # Any try counts: s2 failed at OpenAI and was answered by the backup.
        ("Provider:openai", ["s2", "s1", "p1"]),
        ("provider: OpenAI", ["s2", "s1", "p1"]),
        ("Provider:anthropic", ["s2"]),
        ("provider:openai app:pilot", ["p1"]),
        ("provider:openai zebra", ["s1"]),
        ("provider:nobody", []),
    ],
)
async def test_provider_search_finds_the_requests_with_a_try_there(client, two_apps, search, request_codes):
    assert await found(client, search) == request_codes
    assert sum(count for _, count in provider_counts(await groups(client, "provider", search=search))) == len(
        request_codes
    )


@pytest.mark.parametrize("search", ["Provider:northwind", 'Provider:"Northwind AI"'])
async def test_a_provider_is_found_by_its_shown_name_or_its_short_one(client, engine, search):
    await add_request(engine, "n1", attempt("northwind", is_failed=True), status="failed")
    await add_request(engine, "o1", attempt("openai"))
    assert await found(client, search) == ["n1"]


async def test_a_developer_taken_off_an_app_no_longer_finds_its_requests(client, engine, two_apps):
    await run_sql(engine, "DELETE FROM app_developers WHERE app_id = :app", app=two_apps[0])
    assert await found(client, "developer:raj") == []


async def test_load_more_in_a_group_pages_within_it(client, engine, key_secret):
    _, key = await add_app(engine, "Surveys")
    for number in range(120):
        owner = {"gateway_key_id": key} if number % 2 else {}
        await add_request(engine, f"r{number:03}", created_at=SENT_AT + timedelta(seconds=number), **owner)

    app_id = (await groups(client, "app"))["groups"][0]["app"]["id"]
    first = await listed(client, app=app_id)
    second = await listed(client, app=app_id, before=first["requests"][-1]["request_id"])

    assert (len(first["requests"]), first["more"], len(second["requests"]), second["more"]) == (50, True, 10, False)
    ids = [row["request_id"] for row in first["requests"] + second["requests"]]
    assert ids == [f"r{number:03}" for number in reversed(range(1, 120, 2))]


async def test_the_groups_of_apps_come_50_more_at_a_time_in_as_many_queries_as_one(client, engine, key_secret):
    async def asked(browser):
        return await groups(browser, "app")

    _, key = await add_app(engine, "app 00")
    await add_request(engine, "r00", gateway_key_id=key)
    for_one = len(await queries_of(client, asked))
    for number in range(1, 55):
        _, key = await add_app(engine, f"app {number:02}")
        await add_request(engine, f"r{number:02}", gateway_key_id=key)

    first = await groups(client, "app")
    all_of_them = await groups(client, "app", show=100)

    assert (len(first["groups"]), first["more"], len(all_of_them["groups"]), all_of_them["more"]) == (50, True, 55, False)
    assert [name for name, _ in app_counts(all_of_them)] == [f"app {number:02}" for number in range(55)]
    assert len(await queries_of(client, asked)) == for_one


async def test_an_app_that_moves_up_before_load_more_is_not_left_out(client, engine, key_secret):
    for number in range(51):
        _, key = await add_app(engine, f"app {number:02}")
        await add_request(engine, f"r{number:02}", gateway_key_id=key)
    assert "app 50" not in [name for name, _ in app_counts(await groups(client, "app"))]
    await add_request(engine, "another", gateway_key_id=key)  # the last one is now the first

    names = [name for name, _ in app_counts(await groups(client, "app", show=100))]

    assert names == ["app 50", *(f"app {number:02}" for number in range(50))]


@pytest.mark.parametrize(
    "address",
    [
        "/api/requests?provider=acme",
        "/api/requests?app=0",
        "/api/requests?app=surveys",
        "/api/requests/groups",
        "/api/requests/groups?by=model",
        "/api/requests/groups?by=app&show=0",
    ],
)
async def test_an_unknown_group_is_refused(client, address):
    answer = await client.get(address)
    assert answer.status_code == 400
    assert answer.json()["error"]["type"] == "bad_request"


async def test_only_someone_logged_in_sees_the_groups(client):
    client.cookies.clear()
    assert (await client.get("/api/requests/groups?by=app")).status_code == 401


# Task 81: one status, together with the search and the groups, and how many requests match.


@pytest.mark.parametrize(
    "narrowed, request_codes",
    [
        ({"status": "failed"}, ["u1", "s2", "p2"]),
        ({"status": "done"}, ["s1"]),
        ({"status": "refused"}, ["s3"]),
        ({"status": "started"}, ["p1"]),
        ({"status": "failed", "search": "app:surveys"}, ["s2"]),
        ({"status": "failed", "search": "zebra"}, ["u1"]),
        ({"status": "failed", "search": "developer:mia"}, ["p2"]),
        ({"status": "done", "search": "s1"}, ["s1"]),  # an ID
        ({"status": "failed", "search": "s1"}, []),  # that request is done
    ],
)
async def test_a_status_narrows_the_list_and_the_groups_together_with_the_search(
    client, engine, key_secret, narrowed, request_codes
):
    _, surveys = await add_app(engine, "Surveys")
    _, pilot = await add_app(engine, "Pilot", ("Mia Roy", "mia@acme.test"))
    await add_request(engine, "s1", attempt("openai"), gateway_key_id=surveys)
    await add_request(engine, "s2", attempt("openai"), status="failed", gateway_key_id=surveys)
    await add_request(engine, "s3", status="refused", gateway_key_id=surveys)
    await add_request(engine, "p1", attempt("openai", ended_at=None), status="started", gateway_key_id=pilot)
    await add_request(engine, "p2", attempt("anthropic"), status="failed", gateway_key_id=pilot)
    await add_request(engine, "u1", status="failed", prompt=said("zebra"))

    body = await listed(client, **narrowed)
    assert [row["request_id"] for row in body["requests"]] == request_codes
    assert (body["count"], body["count_is_more"]) == (len(request_codes), False)
    for by in ("app", "provider"):
        grouped = await groups(client, by, **narrowed)
        assert sum(group["requests"] for group in grouped["groups"]) == grouped["count"] == len(request_codes)


async def test_a_status_narrows_an_open_group_and_load_more(client, engine, key_secret):
    app_id, key = await add_app(engine, "Surveys")
    for number in range(120):
        status = "failed" if number % 2 else "done"
        sent_at = SENT_AT + timedelta(seconds=number)
        await add_request(engine, f"r{number:03}", status=status, created_at=sent_at, gateway_key_id=key)

    first = await listed(client, app=app_id, status="failed")
    before = first["requests"][-1]["request_id"]
    second = await listed(client, app=app_id, status="failed", before=before)

    ids = [row["request_id"] for row in first["requests"] + second["requests"]]
    assert ids == [f"r{number:03}" for number in reversed(range(1, 120, 2))]
    assert (first["count"], second["more"]) == (60, False)
    assert "count" not in second  # only the first page counts


@pytest.mark.parametrize("saved, count, count_is_more", [(999, 999, False), (1000, 1000, True), (1234, 1000, True)])
async def test_the_count_stops_at_1000(client, engine, saved, count, count_is_more):
    await run_sql(
        engine,
        "INSERT INTO requests (request_code, prompt, status)"
        " SELECT 'r' || n, 'x', 'refused' FROM generate_series(1, :saved) n",
        saved=saved,
    )
    for body in (await listed(client), await groups(client, "app"), await groups(client, "provider")):
        assert (body["count"], body["count_is_more"]) == (count, count_is_more)
    assert len((await listed(client))["requests"]) == 50


async def test_the_count_of_the_groups_takes_in_the_apps_not_shown(client, two_apps):
    body = await groups(client, "app", show=1)
    assert (len(body["groups"]), body["more"], body["count"]) == (1, True, 6)


@pytest.mark.parametrize("path", ["/api/requests", "/api/requests/groups?by=app"])
async def test_an_unknown_status_is_refused(client, path):
    answer = await client.get(path, params={"by": "app", "status": "running"})
    assert answer.status_code == 400
    assert answer.json()["error"]["type"] == "bad_request"
