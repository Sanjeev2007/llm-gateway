"""Batch 3, task 9: locked keys and the seed script. Task 120: a key's fingerprint."""
from base64 import urlsafe_b64encode

from cryptography.fernet import Fernet
import pytest
from sqlalchemy import text

from app.core.dashboard_errors import DashboardError
from app.core.key_lock import KeySecretError, check_secret, fingerprint_of, lock_key, make_key, unlock_key
from scripts.seed import seed


def test_new_key_starts_with_gw_and_is_different_each_time():
    a, b = make_key(), make_key()
    assert a.startswith("gw_") and b.startswith("gw_")
    assert a != b


def test_locked_key_unlocks_to_the_same_key_and_does_not_contain_it(key_secret):
    plain = make_key()
    stored = lock_key(plain)
    for text_of_key in (plain, plain[3:]):  # not even without the gw_ prefix
        assert text_of_key not in str(stored)
    assert unlock_key(stored["encrypted_key"]) == plain


def test_key_locked_with_one_secret_cannot_be_unlocked_with_another(key_secret):
    locked = lock_key(make_key())["encrypted_key"]
    other = Fernet.generate_key().decode()
    with pytest.raises(KeySecretError):
        unlock_key(locked, secret=other)


def test_a_key_always_has_the_same_fingerprint_and_another_key_or_secret_gives_another(key_secret):
    plain = make_key()
    first, second = lock_key(plain), lock_key(plain)
    assert first["encrypted_key"] != second["encrypted_key"]
    assert first["key_fingerprint"] == second["key_fingerprint"] == fingerprint_of(plain)
    assert fingerprint_of(make_key()) != fingerprint_of(plain)
    assert fingerprint_of(plain, Fernet.generate_key().decode()) != fingerprint_of(plain)


@pytest.mark.parametrize("typed", ["{}", " {}\n", "{}\t"])
@pytest.mark.parametrize("ending", ["=", ""])
def test_a_secret_that_locks_keys_makes_the_same_fingerprint_however_it_is_typed(key_secret, typed, ending):
    secret = typed.format(key_secret.removesuffix("=") + ending)
    stored = lock_key("gw_example", secret)
    assert unlock_key(stored["encrypted_key"], key_secret) == "gw_example"
    assert stored["key_fingerprint"] == fingerprint_of("gw_example", key_secret)


@pytest.mark.parametrize("ending", ["+/8=", "==", "!="])  # standard base64 letters, one "=" too many, another symbol
def test_a_secret_in_another_form_is_refused_before_a_key_is_stored(monkeypatch, ending):
    monkeypatch.setenv("GATEWAY_KEY_SECRET", "A" * 40 + ending)
    with pytest.raises(KeySecretError, match="not a valid secret"):
        check_secret()


def test_the_way_a_fingerprint_is_made_never_changes():
    """If this fails, every stored key stops working: put the way back, don't change the text here."""
    secret = urlsafe_b64encode(bytes(32)).decode()
    assert fingerprint_of("gw_example", secret) == "4fa592cfd0edd920f17c421161b1b2a3b2996b984e72d6a8ac3a40164c6be4cc"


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
        keys = (await conn.execute(text("SELECT encrypted_key, app_id, is_cancelled FROM gateway_keys"))).all()
        # The whole database dumped as text: the readable key must not appear anywhere.
        dump = await conn.scalar(
            text("SELECT string_agg(t::text, ' ') FROM (SELECT * FROM gateway_keys) t")
        ) or ""
        dump += await conn.scalar(text("SELECT string_agg(t::text, ' ') FROM (SELECT * FROM apps) t")) or ""

    assert len(apps) == 1 and apps[0].name == "App 1"
    assert len(keys) == 1
    stored = keys[0]
    assert stored.app_id == apps[0].id
    assert stored.is_cancelled is False
    assert stored.encrypted_key != printed
    assert printed not in dump
    assert unlock_key(stored.encrypted_key) == printed  # admin can still see it


async def test_seed_run_twice_is_refused_and_leaves_one_app(engine, key_secret):
    await seed(engine)
    with pytest.raises(DashboardError, match="app name already taken"):
        await seed(engine)
    async with engine.connect() as conn:
        assert await conn.scalar(text("SELECT count(*) FROM apps")) == 1
        assert await conn.scalar(text("SELECT count(*) FROM gateway_keys")) == 1


async def test_seed_without_secret_adds_nothing(engine, monkeypatch):
    monkeypatch.delenv("GATEWAY_KEY_SECRET", raising=False)
    with pytest.raises(KeySecretError):
        await seed(engine)
    async with engine.connect() as conn:
        assert await conn.scalar(text("SELECT count(*) FROM apps")) == 0
