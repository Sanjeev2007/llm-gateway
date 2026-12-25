"""Task 17: short replies by default, long replies when asked, capped at the long limit."""
from pathlib import Path
import re

import pytest
from sqlalchemy import text

from app.core.settings import DEFAULT_SETTINGS_PATH, SettingsError, load_settings
from tests.helpers import FakeProvider, running_gateway, send, write_settings_file


def _words(count: int) -> str:
    return " ".join(f"w{i}" for i in range(count))


def test_settings_loads_short_and_long_reply_limits():
    loaded = load_settings(DEFAULT_SETTINGS_PATH)
    assert (loaded.short_reply_limit, loaded.long_reply_limit) == (500, 4000)


@pytest.mark.parametrize(
    ("changes", "expected"),
    [
        ({"short_reply_limit": None}, "missing required field(s): short_reply_limit"),
        ({"long_reply_limit": None}, "missing required field(s): long_reply_limit"),
        ({"short_reply_limit": 0}, "short_reply_limit must be a whole number above 0"),
        ({"long_reply_limit": -10}, "long_reply_limit must be a whole number above 0"),
        ({"short_reply_limit": "500"}, "short_reply_limit must be a whole number above 0"),
        ({"short_reply_limit": True}, "short_reply_limit must be a whole number above 0"),
        ({"short_reply_limit": 5000, "long_reply_limit": 4000}, "cannot be above long_reply_limit"),
    ],
)
def test_invalid_reply_limits_in_settings_refuse_to_start(tmp_path: Path, changes: dict, expected: str):
    with pytest.raises(SettingsError, match=re.escape(expected)):
        load_settings(write_settings_file(tmp_path, **changes))


async def test_request_without_max_tokens_stops_at_short_limit(engine, app_key):
    async with running_gateway() as client:
        response = await send(client, app_key, _words(800))

    assert response.status_code == 200
    body = response.json()
    choice = body["choices"][0]
    assert choice["finish_reason"] == "length"
    assert len(choice["message"]["content"].split()) == 500
    assert body["usage"]["completion_tokens"] == 500
    async with engine.connect() as conn:
        assert await conn.scalar(text("SELECT output_tokens FROM request_attempts")) == 500


async def test_short_reply_that_finishes_naturally_has_stop_finish_reason(app_key):
    async with running_gateway() as client:
        response = await send(client, app_key, "Hello there")

    assert response.status_code == 200
    assert response.json()["choices"][0]["finish_reason"] == "stop"


async def test_asking_for_a_long_reply_runs_longer(app_key):
    async with running_gateway() as client:
        response = await send(client, app_key, _words(800), max_tokens=1200)

    assert response.status_code == 200
    body = response.json()
    choice = body["choices"][0]
    assert choice["finish_reason"] == "stop"
    assert body["usage"]["completion_tokens"] == 804
    assert len(choice["message"]["content"].split()) == 804


async def test_asking_for_more_than_long_limit_is_capped_at_4000(app_key):
    async with running_gateway() as client:
        response = await send(client, app_key, _words(4500), max_tokens=10000)

    assert response.status_code == 200
    body = response.json()
    choice = body["choices"][0]
    assert choice["finish_reason"] == "length"
    assert body["usage"]["completion_tokens"] == 4000
    assert len(choice["message"]["content"].split()) == 4000


async def test_asking_for_a_shorter_limit_cuts_there(app_key):
    async with running_gateway() as client:
        response = await send(client, app_key, _words(50), max_tokens=10)

    assert response.status_code == 200
    body = response.json()
    assert body["choices"][0]["finish_reason"] == "length"
    assert body["usage"]["completion_tokens"] == 10


@pytest.mark.parametrize("bad_limit", [0, -1, -500, "500", 12.5, True, False, [], {}])
async def test_invalid_max_tokens_returns_400_without_calling_provider(engine, app_key, bad_limit):
    spy = FakeProvider()
    async with running_gateway(providers={"northwind": spy}) as client:
        response = await send(client, app_key, "Hi", max_tokens=bad_limit)

    assert response.status_code == 400
    assert response.json()["error"]["type"] == "bad_request"
    assert response.json()["error"]["message"] == "bad request: max_tokens must be a whole number above 0"
    assert spy.called is False
    async with engine.connect() as conn:
        status, reason = (await conn.execute(text("SELECT status, status_reason FROM requests"))).one()
        assert (status, reason) == ("refused", "bad request: max_tokens must be a whole number above 0")
        assert await conn.scalar(text("SELECT count(*) FROM request_attempts")) == 0
