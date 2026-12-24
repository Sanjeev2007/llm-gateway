"""Batch 4, task 10: every request needs a working gateway key. Task 120: it's found by its fingerprint."""
from cryptography.fernet import Fernet
import pytest
from sqlalchemy import text

from app.core.key_lock import fingerprint_of, make_key
from scripts.seed import seed
from tests.helpers import FakeProvider, query_rows, run_sql, running_gateway, save_key, send


async def test_working_key_gets_a_reply(app_key):
    async with running_gateway() as client:
        response = await send(client, app_key)
    assert response.status_code == 200


@pytest.mark.parametrize(
    "header",
    [
        None, "", "Bearer", "Bearer ", "Bearer gw_made_up", "Basic abc", "Bearer ключ",
        pytest.param(f"Bearer gw_{'x' * 50_000}", id="very-long"),
    ],
)
async def test_missing_or_made_up_key_is_invalid_and_nothing_is_sent(app_key, header):
    spy = FakeProvider()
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
        await conn.execute(text("UPDATE gateway_keys SET is_cancelled = true"))
    spy = FakeProvider()
    async with running_gateway(providers={"northwind": spy}) as client:
        response = await send(client, app_key)
    assert response.status_code == 401
    assert response.json()["error"]["message"] == "key cancelled"
    assert spy.called is False


async def test_new_key_works_after_the_old_one_is_cancelled(engine, app_key):
    new_key = make_key()
    async with engine.begin() as conn:
        await conn.execute(text("UPDATE gateway_keys SET is_cancelled = true"))
    await save_key(engine, 1, new_key)
    async with running_gateway() as client:
        assert (await send(client, new_key)).status_code == 200
        assert (await send(client, app_key)).json()["error"]["message"] == "key cancelled"


async def test_key_locked_with_another_secret_is_refused_and_does_not_break_other_apps(engine, app_key):
    other = await run_sql(engine, "INSERT INTO apps (name) VALUES ('Other') RETURNING id")
    other_key = make_key()
    await save_key(engine, other, other_key, secret=Fernet.generate_key().decode())
    async with running_gateway() as client:
        assert (await send(client, other_key)).json()["error"]["message"] == "invalid key"
        assert (await send(client, app_key)).status_code == 200


async def test_a_key_works_with_a_secret_whose_last_equals_sign_is_missing(app_key, key_secret, monkeypatch):
    monkeypatch.setenv("GATEWAY_KEY_SECRET", key_secret.removesuffix("="))
    async with running_gateway() as client:
        assert (await send(client, app_key)).status_code == 200


async def test_a_key_without_a_fingerprint_is_never_found(engine, app_key):
    await run_sql(engine, "UPDATE gateway_keys SET key_fingerprint = NULL")
    async with running_gateway() as client:
        assert (await send(client, app_key)).json()["error"]["message"] == "invalid key"


async def test_a_request_unlocks_no_key(engine, app_key, monkeypatch):
    old_key = make_key()
    await save_key(engine, 1, old_key, cancelled=True)

    def refuse(*args, **kwargs):
        raise AssertionError("a request tried to unlock a key")

    monkeypatch.setattr(Fernet, "decrypt", refuse)
    async with running_gateway() as client:
        assert (await send(client, app_key)).status_code == 200
        assert (await send(client, old_key)).json()["error"]["message"] == "key cancelled"
        assert (await send(client, make_key())).json()["error"]["message"] == "invalid key"


async def test_each_key_is_its_own_apps(engine, app_key):
    keys = {"survey-chat": app_key} | {name: await seed(engine, name) for name in ("two", "three")}
    async with running_gateway() as client:
        for key in keys.values():
            assert (await send(client, key)).status_code == 200
    sent = await query_rows(
        engine,
        "SELECT k.key_fingerprint, r.request_code FROM requests r JOIN gateway_keys k ON k.id = r.gateway_key_id",
    )
    names = {fingerprint: request_code.split("_")[0] for fingerprint, request_code in sent}
    assert names == {fingerprint_of(key): name for name, key in keys.items()}
