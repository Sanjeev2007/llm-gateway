"""Batch 7, task 15: the fake provider misbehaves on command."""
import asyncio

import pytest

from app.services.providers import northwind
from tests.helpers import failures, mark_down, running_gateway, send, sign_up


async def _set_mode(client, mode):
    await sign_up(client)  # the first person is an admin
    return await client.put("/api/providers/northwind/mode", json={"mode": mode})


@pytest.mark.parametrize(
    ("mode", "kind", "error"),
    [
        ("error", "hiccup", "500 server error"),
        ("too_many_requests", "too_fast", "429 too many requests"),
        ("out_of_money", "out_of_money", "402 out of money"),
        ("written_wrong", "written_wrong", "400 written wrong"),
    ],
)
async def test_modes_that_refuse(engine, app_key, mode, kind, error):
    async with running_gateway() as client:
        await mark_down(client, "openai")  # the backup
        assert (await _set_mode(client, mode)).status_code == 200
        response = await send(client, app_key)
    assert response.status_code == 502
    tries = await failures(engine)
    assert len(tries) == (2 if kind == "hiccup" else 1)
    assert all(tried_kind == kind and text.startswith(error) for tried_kind, text in tries)


async def test_slow_mode_still_gives_the_full_reply(app_key, monkeypatch):
    monkeypatch.setattr(northwind, "SLOW_SECONDS_PER_WORD", 0.05)
    async with running_gateway() as client:
        await _set_mode(client, "slow")
        start = asyncio.get_running_loop().time()
        response = await send(client, app_key, "Hi")
        took = asyncio.get_running_loop().time() - start
    assert took >= 0.2  # 5 words
    assert response.json()["choices"][0]["message"]["content"].endswith("received: Hi")


@pytest.mark.parametrize(("mode", "words"), [("never_starts", 0), ("stops_halfway", 2)])
async def test_modes_that_go_silent(mode, words):
    provider = northwind.NorthwindProvider()
    provider.mode = mode
    pieces = []

    async def listen():
        async for chunk in provider.stream_chat("northwind-1", [{"role": "user", "content": "Hi"}]):
            pieces.append(chunk.text)

    with pytest.raises(TimeoutError):
        await asyncio.wait_for(listen(), timeout=0.1)
    assert len(pieces) == words


async def test_unknown_mode_is_refused_and_changes_nothing(app_key):
    async with running_gateway() as client:
        assert (await _set_mode(client, "on_fire")).status_code == 400
        assert (await send(client, app_key)).status_code == 200


async def test_mode_goes_back_to_normal_after_a_restart(app_key):
    async with running_gateway() as client:
        await _set_mode(client, "error")
        assert (await send(client, app_key)).status_code == 402  # tried the backup, where it has no budget
    async with running_gateway() as client:
        assert (await send(client, app_key)).status_code == 200
