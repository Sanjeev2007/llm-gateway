"""Batch 5, tasks 11, 12, 14: every request is saved, and every error has its reason and ID."""
from datetime import UTC, datetime
import re

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from app.providers.base import Provider, ProviderChunk, ProviderError
from app.request_ids import make_request_id
from tests.helpers import running_gateway, send

ID_SHAPE = r"_\d{8}_\d{6}_[a-z0-9]{4}"


async def _rows(engine):
    async with engine.connect() as conn:
        return (await conn.execute(text("SELECT * FROM requests ORDER BY sent_at"))).all()


async def test_one_request_gives_one_done_row_with_prompt_and_reply(engine, app_key):
    async with running_gateway() as client:
        response = await send(client, app_key, "Hello there")
    [row] = await _rows(engine)
    assert re.fullmatch("survey-chat" + ID_SHAPE, row.request_id)
    assert response.json()["id"] == row.request_id
    assert (row.status, row.reason) == ("done", None)
    assert "Hello there" in row.prompt and '"model"' in row.prompt  # the full request
    assert row.reply == response.json()["choices"][0]["message"]["content"]
    assert row.sent_at <= row.received_at
    assert row.key_id is not None


async def test_saved_as_started_before_the_company_is_called(engine, app_key):
    seen = []

    class LooksAtTheLog(Provider):
        company = "northwind"

        async def stream_chat(self, model, messages, **_):
            seen.extend((r.status, r.received_at) for r in await _rows(engine))
            yield ProviderChunk(text="ok", tokens_in=1, tokens_out=1)

    async with running_gateway(providers={"northwind": LooksAtTheLog()}) as client:
        await send(client, app_key)
    assert seen == [("started", None)]


@pytest.mark.parametrize("failure", [ProviderError("server error"), RuntimeError("a bug in the gateway")])
async def test_company_failure_is_saved_as_failed(engine, app_key, failure):
    class Fails(Provider):
        company = "northwind"

        async def stream_chat(self, model, messages, **_):
            raise failure
            yield

    async with running_gateway(providers={"northwind": Fails()}) as client:
        response = await send(client, app_key)
    [row] = await _rows(engine)
    assert response.status_code == 502
    assert (row.status, row.reason, row.reply, row.received_at) == ("failed", "provider failed", None, None)
    assert response.json()["error"]["request_id"] == row.request_id


async def test_database_refuses_a_request_for_a_key_that_does_not_exist(engine):
    with pytest.raises(IntegrityError):
        async with engine.begin() as conn:
            await conn.execute(
                text("INSERT INTO requests (request_id, key_id, status, prompt, sent_at) VALUES ('x', 999, 'done', '', now())")
            )


async def test_database_refuses_an_unknown_status(engine):
    with pytest.raises(IntegrityError):
        async with engine.begin() as conn:
            await conn.execute(
                text("INSERT INTO requests (request_id, status, prompt, sent_at) VALUES ('x', 'maybe', '', now())")
            )


async def test_three_mixed_requests_give_three_rows_with_the_same_reason_as_the_error(engine, app_key):
    async with running_gateway() as client:
        made_up = await send(client, "gw_made_up")
        no_model = await client.post(
            "/v1/chat/completions",
            headers={"Authorization": f"Bearer {app_key}"},
            json={"messages": [{"role": "user", "content": "Hi"}]},
        )
        async with engine.begin() as conn:
            await conn.execute(text("UPDATE keys SET cancelled = true"))
        cancelled = await send(client, app_key)

    rows = await _rows(engine)
    assert [(r.status, r.reason) for r in rows] == [
        ("refused", "invalid key"),
        ("refused", "bad request: model is required"),
        ("refused", "key cancelled"),
    ]
    assert re.fullmatch("invalid" + ID_SHAPE, rows[0].request_id)
    assert [r.key_id is None for r in rows] == [True, False, False]
    for row, response in zip(rows, (made_up, no_model, cancelled)):
        error = response.json()["error"]
        assert (error["message"], error["request_id"]) == (row.reason, row.request_id)
        assert set(error) == {"type", "message", "request_id"}
        assert row.received_at is None


async def test_asking_for_streaming_is_refused_and_nothing_is_sent(engine, app_key):
    async with running_gateway() as client:
        response = await send(client, app_key, stream=True)
    [row] = await _rows(engine)
    assert response.status_code == 400
    assert response.json()["error"]["message"] == "bad request: streaming is not supported"
    assert (row.status, row.reason) == ("refused", "bad request: streaming is not supported")
    async with engine.connect() as conn:
        assert await conn.scalar(text("SELECT count(*) FROM parts")) == 0


async def test_a_company_that_is_not_connected_yet_is_refused_without_a_part(engine, app_key):
    async with running_gateway() as client:
        response = await send(client, app_key, model="gpt-6-luna")
    [row] = await _rows(engine)
    assert response.status_code == 501
    assert response.json()["error"]["message"] == "provider 'openai' is not implemented yet"
    assert (row.status, row.reason) == ("refused", "provider 'openai' is not implemented yet")
    async with engine.connect() as conn:
        assert await conn.scalar(text("SELECT count(*) FROM parts")) == 0


async def test_stream_false_gets_a_normal_reply(app_key):
    async with running_gateway() as client:
        assert (await send(client, app_key, stream=False)).status_code == 200


@pytest.mark.parametrize("body", [b"", b"not json", b"[1]", b'"\\u0000"', b"\x00\xff", b"[" * 100_000])
async def test_a_body_that_is_not_a_request_is_a_saved_bad_request(engine, app_key, body):
    async with running_gateway() as client:
        response = await client.post(
            "/v1/chat/completions", headers={"Authorization": f"Bearer {app_key}"}, content=body
        )
    assert response.status_code == 400
    assert response.json()["error"]["message"].startswith("bad request: ")
    assert len(await _rows(engine)) == 1


async def test_odd_characters_in_a_message_do_not_break_the_log(engine, app_key):
    async with running_gateway() as client:
        response = await client.post(
            "/v1/chat/completions",
            headers={"Authorization": f"Bearer {app_key}"},
            content=rb'{"model": "northwind-1", "messages": [{"role": "user", "content": "a \u0000 b \ud800 c"}]}',
        )
    assert response.status_code == 200
    [row] = await _rows(engine)
    assert row.status == "done"


async def test_a_taken_id_gets_another_random_part(engine, app_key, monkeypatch):
    randoms = iter("aaaa" + "aaaa" + "bbbb")
    monkeypatch.setattr("app.request_ids.secrets.choice", lambda _: next(randoms))
    fixed = datetime(2026, 12, 21, 10, 15, tzinfo=UTC)
    async with running_gateway() as client:
        monkeypatch.setattr(client.app.state.clock, "now", lambda: fixed)
        assert (await send(client, app_key)).status_code == 200
        assert (await send(client, app_key)).status_code == 200
    ids = sorted(r.request_id for r in await _rows(engine))
    assert [i[-4:] for i in ids] == ["aaaa", "bbbb"]


def test_id_uses_the_local_time_and_a_lowercase_app_name():
    when = datetime(2026, 12, 21, 10, 15, 0).astimezone()
    assert re.fullmatch(r"survey-chat_20261221_101500_[a-z0-9]{4}", make_request_id("Survey chat", when))
    assert make_request_id(None, when).startswith("invalid_20261221_101500_")
