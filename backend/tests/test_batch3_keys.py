"""Batch 3, task 9: locked keys and the seed script."""
from cryptography.fernet import Fernet
import pytest
from sqlalchemy import text

from app.core.dashboard_errors import DashboardError
from app.core.key_lock import KeySecretError, lock_key, make_key, unlock_key
from scripts.seed import seed


def test_new_key_starts_with_gw_and_is_different_each_time():
    a, b = make_key(), make_key()
    assert a.startswith("gw_") and b.startswith("gw_")
    assert a != b


def test_locked_key_unlocks_to_the_same_key_and_does_not_contain_it(key_secret):
    plain = make_key()
    locked = lock_key(plain)
    assert plain not in locked
    assert plain[3:] not in locked  # not even without the gw_ prefix
    assert unlock_key(locked) == plain


def test_key_locked_with_one_secret_cannot_be_unlocked_with_another(key_secret):
    locked = lock_key(make_key())
    other = Fernet.generate_key().decode()
    with pytest.raises(KeySecretError):
        unlock_key(locked, secret=other)


def test_missing_secret_stops_with_clear_error(monkeypatch):
    monkeypatch.delenv("GATEWAY_KEY_SECRET", raising=False)
    with pytest.raises(KeySecretError, match="GATEWAY_KEY_SECRET"):
        lock_key(make_key())


def test_bad_secret_stops_with_clear_error(monkeypatch):
    monkeypatch.setenv("GATEWAY_KEY_SECRET", "not-a-real-secret")
    with pytest.raises(KeySecretError, match="not a valid secret"):
        lock_key(make_key())


async def test_seed_adds_app_and_key_and_printed_key_is_not_in_database(engine, key_secret):
    printed = await seed(engine)

    async with engine.connect() as conn:
        apps = (await conn.execute(text("SELECT id, name FROM apps"))).all()
        keys = (await conn.execute(text("SELECT key, app_id, cancelled FROM keys"))).all()
        # The whole database dumped as text: the readable key must not appear anywhere.
        dump = await conn.scalar(
            text("SELECT string_agg(t::text, ' ') FROM (SELECT * FROM keys) t")
        ) or ""
        dump += await conn.scalar(text("SELECT string_agg(t::text, ' ') FROM (SELECT * FROM apps) t")) or ""

    assert len(apps) == 1 and apps[0].name == "App 1"
    assert len(keys) == 1
    stored = keys[0]
    assert stored.app_id == apps[0].id
    assert stored.cancelled is False
    assert stored.key != printed
    assert printed not in dump
    assert unlock_key(stored.key) == printed  # admin can still see it


async def test_seed_run_twice_is_refused_and_leaves_one_app(engine, key_secret):
    await seed(engine)
    with pytest.raises(DashboardError, match="app name already taken"):
        await seed(engine)
    async with engine.connect() as conn:
        assert await conn.scalar(text("SELECT count(*) FROM apps")) == 1
        assert await conn.scalar(text("SELECT count(*) FROM keys")) == 1


async def test_seed_without_secret_adds_nothing(engine, monkeypatch):
    monkeypatch.delenv("GATEWAY_KEY_SECRET", raising=False)
    with pytest.raises(KeySecretError):
        await seed(engine)
    async with engine.connect() as conn:
        assert await conn.scalar(text("SELECT count(*) FROM apps")) == 0
