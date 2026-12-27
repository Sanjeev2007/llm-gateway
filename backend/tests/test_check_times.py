"""Task 97: the gateway's own checks take under 100 ms (US-NF4).

How many milliseconds they take is measured by scripts/check_times.py. On a busy computer a test of that would fail now
and then, so the tests here watch what the time comes from: how many queries a request takes, and that none of them gets
slower as the request log grows.
"""
import re

import pytest

from app.main import create_app
from app.services.providers.northwind import NorthwindProvider
from scripts.check_times import check_times
from scripts.many_requests import ManyRequestsError
from tests.helpers import make_settings, queries_of, queries_with_values_of, query_rows, running_gateway, send

# One more is about half a millisecond more, for each request. If a request needs it, measure again and raise this.
MOST_QUERIES = 18
WHOLE_LOG_READ = re.compile(r"Seq Scan on (requests|request_attempts|request_checks)")


@pytest.mark.parametrize("stream", [False, True])
async def test_a_normal_request_takes_few_queries_also_after_others(engine, app_key, stream):
    async with running_gateway() as client:
        await send(client, app_key)
        for _ in range(3):
            assert len(await queries_of(client, lambda browser: send(browser, app_key, stream=stream))) <= MOST_QUERIES


async def test_no_query_of_a_request_has_to_read_the_whole_log(engine, app_key):
    async with running_gateway() as client:
        queries = await queries_with_values_of(client, lambda browser: send(browser, app_key))

    async with engine.connect() as conn:
        # PostgreSQL reads a table as small as here in one go. With this, it does so only if there's no index to use.
        await conn.exec_driver_sql("SET enable_seqscan = off")
        for query, values in queries:
            plan = "\n".join((await conn.exec_driver_sql(f"EXPLAIN {query}", values)).scalars())
            assert not WHOLE_LOG_READ.search(plan), f"{query}\n{plan}"


async def test_the_script_measures_with_the_log_as_it_is_and_with_many_requests(engine, key_secret, capsys, monkeypatch):
    monkeypatch.setattr("scripts.check_times.ROUNDS", 1)
    app = create_app(make_settings(), providers={"northwind": NorthwindProvider()})
    await check_times(app, count=50)

    lines = capsys.readouterr().out.splitlines()
    measured = [line.split()[0] for line in lines if re.search("one by one|all at once|streamed", line)]
    assert measured == ["0", "20", "40", "110", "130", "150"]
    assert await query_rows(engine, "SELECT count(*) FROM request_checks") == [(4 * 120,)]


async def test_the_script_refuses_a_database_without_test_in_its_name():
    # No server answers here, so anything but the refusal would fail to connect.
    app = create_app(make_settings(database_url="postgresql+asyncpg://nobody@127.0.0.1:1/llm_gateway_real"))
    with pytest.raises(ManyRequestsError, match="not a test database"):
        await check_times(app)
