"""Batch 4, task 10: every request needs a working gateway key."""
from cryptography.fernet import Fernet
import pytest
from sqlalchemy import text

from app.key_lock import lock_key, make_key
from app.providers.base import Provider, ProviderChunk
from tests.helpers import running_gateway, send


class SpyProvider(Provider):
    company = "northwind"
    called = False

    async def stream_chat(self, model, messages, **_):
        self.called = True
        yield ProviderChunk(text="ok", tokens_in=1, tokens_out=1)


async def test_working_key_gets_a_reply(app_key):
    async with running_gateway() as client:
        response = await send(client, app_key)
    assert response.status_code == 200


@pytest.mark.parametrize("header", [None, "", "Bearer", "Bearer ", "Bearer gw_made_up", "Basic abc", "Bearer ключ"])
async def test_missing_or_made_up_key_is_invalid_and_nothing_is_sent(app_key, header):
    spy = SpyProvider()
    async with running_gateway(providers={"northwind": spy}) as client:
        headers = {} if header is None else {"Authorization": header.encode()}
        response = await client.post("/v1/chat/completions", headers=headers, json={})
    assert response.status_code == 401
    assert response.json()["error"]["message"] == "invalid key"
    assert spy.called is False


async def test_part_of_a_key_is_invalid(app_key):
    async with running_gateway() as client:
        response = await send(client, app_key[:-1])
    assert response.json()["error"]["message"] == "invalid key"


async def test_cancelled_key_is_refused_and_nothing_is_sent(engine, app_key):
    async with engine.begin() as conn:
        await conn.execute(text("UPDATE keys SET cancelled = true"))
    spy = SpyProvider()
    async with running_gateway(providers={"northwind": spy}) as client:
        response = await send(client, app_key)
    assert response.status_code == 401
    assert response.json()["error"]["message"] == "key cancelled"
    assert spy.called is False


async def test_new_key_works_after_the_old_one_is_cancelled(engine, app_key):
    new_key = make_key()
    async with engine.begin() as conn:
        await conn.execute(text("UPDATE keys SET cancelled = true"))
        await conn.execute(text("INSERT INTO keys (key, app_id) SELECT :k, id FROM apps"), {"k": lock_key(new_key)})
    async with running_gateway() as client:
        assert (await send(client, new_key)).status_code == 200
        assert (await send(client, app_key)).json()["error"]["message"] == "key cancelled"


async def test_key_locked_with_another_secret_does_not_break_other_apps(engine, app_key):
    async with engine.begin() as conn:
        other = await conn.scalar(text("INSERT INTO apps (name) VALUES ('Other') RETURNING id"))
        locked = lock_key(make_key(), secret=Fernet.generate_key().decode())
        await conn.execute(text("INSERT INTO keys (key, app_id) VALUES (:k, :a)"), {"k": locked, "a": other})
    async with running_gateway() as client:
        assert (await send(client, app_key)).status_code == 200
