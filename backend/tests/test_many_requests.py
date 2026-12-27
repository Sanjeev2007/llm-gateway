"""Task 79: the helper that fills a test database's request log."""
import pytest

from app.core.db import create_engine_for_url
from scripts.many_requests import APPS, ManyRequestsError, add_many_requests
from tests.helpers import make_settings, query_rows, running_gateway, sign_up


async def test_it_adds_that_many_requests_across_apps_and_statuses_with_their_tries(engine, key_secret):
    await add_many_requests(engine, make_settings(), 3000)

    assert await query_rows(engine, "SELECT count(*) FROM requests") == [(3000,)]
    statuses = await query_rows(engine, "SELECT DISTINCT status::text FROM requests")
    assert sorted(statuses) == [("done",), ("failed",), ("refused",), ("started",)]
    # Every request but a refused one has a try, and no money is on it: no budget paid.
    assert await query_rows(
        engine,
        "SELECT count(*) FROM requests r WHERE (r.status = 'refused')"
        " = EXISTS (SELECT 1 FROM request_attempts a WHERE a.request_id = r.id)",
    ) == [(0,)]
    assert await query_rows(
        engine,
        "SELECT count(*) FROM request_attempts WHERE reserved_amount IS NOT NULL OR budget_month_id IS NOT NULL",
    ) == [(0,)]
    # Where the backup was needed, the try that failed comes first.
    both = await query_rows(
        engine,
        "SELECT bool_and(first_failed) AND bool_and(NOT last_failed), count(*) > 0 FROM ("
        " SELECT (array_agg(is_failed ORDER BY id))[1] AS first_failed,"
        " (array_agg(is_failed ORDER BY id DESC))[1] AS last_failed"
        " FROM request_attempts GROUP BY request_id HAVING count(*) = 2) t",
    )
    assert both == [(True, True)]
    by_app = await query_rows(
        engine,
        "SELECT a.name, count(*) FROM requests r JOIN gateway_keys k ON k.id = r.gateway_key_id"
        " JOIN apps a ON a.id = k.app_id GROUP BY a.name",
    )
    assert sorted(name for name, _ in by_app) == sorted(APPS)
    ((days,),) = await query_rows(engine, "SELECT max(created_at) - min(created_at) FROM requests")
    assert 85 <= days.days <= 90


async def test_every_failed_try_says_how_it_failed_and_no_other_try_does(engine, key_secret):
    await add_many_requests(engine, make_settings(), 200)

    query = "SELECT DISTINCT is_failed, failure_kind::text FROM request_attempts ORDER BY is_failed"
    assert await query_rows(engine, query) == [(False, None), (True, "hiccup")]


async def test_a_second_run_adds_as_many_again_to_the_same_apps(engine, key_secret):
    await add_many_requests(engine, make_settings(), 200)
    await add_many_requests(engine, make_settings(), 200)

    assert await query_rows(engine, "SELECT count(*) FROM requests") == [(400,)]
    assert await query_rows(engine, "SELECT count(*) FROM apps") == [(len(APPS),)]


async def test_the_dashboard_lists_what_it_added(engine, key_secret):
    await add_many_requests(engine, make_settings(), 200)
    async with running_gateway() as client:
        await sign_up(client)
        body = (await client.get("/api/requests", params={"search": "developer:maria"})).json()
    assert body["requests"] and {row["app"]["name"] for row in body["requests"]} == {"Load survey chat"}


async def test_a_database_without_test_in_its_name_is_refused_and_nothing_is_tried():
    # No server answers here, so anything but the refusal would fail to connect.
    engine = create_engine_for_url("postgresql+asyncpg://nobody@127.0.0.1:1/llm_gateway_real")
    with pytest.raises(ManyRequestsError, match="not a test database"):
        await add_many_requests(engine, make_settings(), 10)
    await engine.dispose()
