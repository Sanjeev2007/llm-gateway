"""Gateway keys: make one, lock it, unlock it, find it.

Keys are stored locked (encrypted), not hashed, so an admin
can see a key any time. The secret lives in .env as GATEWAY_KEY_SECRET.
Next to it is the key's fingerprint, which finds the key without unlocking any.
"""
from base64 import urlsafe_b64decode
import hmac
import os
import secrets

from cryptography.fernet import Fernet, InvalidToken
from cryptography.hazmat.primitives.hashes import SHA256
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

KEY_PREFIX = "gw_"  # shows at a glance that it is a gateway key, not a provider's key
SECRET_ENV_NAME = "GATEWAY_KEY_SECRET"
# What the second secret is for. Changing it changes every fingerprint, and then no stored key is found.
FINGERPRINT_PURPOSE = b"llm-gateway: gateway key fingerprint"


class KeySecretError(Exception):
    """The .env secret is missing or not a valid secret."""


def make_key() -> str:
    """A new random gateway key, e.g. gw_k3J9..."""
    return KEY_PREFIX + secrets.token_urlsafe(32)


def _read_secret(secret: str | None) -> str:
    value = secret if secret is not None else os.environ.get(SECRET_ENV_NAME)
    if not value:
        raise KeySecretError(
            f"{SECRET_ENV_NAME} is not set in .env. Make one with:\n"
            '  uv run python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"'
        )
    return value


def _fernet(secret: str | None = None) -> Fernet:
    value = _read_secret(secret)
    try:
        return Fernet(value.encode())
    except (ValueError, TypeError) as exc:
        raise KeySecretError(f"{SECRET_ENV_NAME} is not a valid secret: {exc}") from exc


def check_secret() -> None:
    """Raise KeySecretError if the secret in .env is missing or not valid."""
    _fernet()


def lock_key(plain_key: str, secret: str | None = None) -> dict[str, str]:
    """What the database stores of a key: the columns `encrypted_key` and `key_fingerprint`.

    Always both, because a key stored without its fingerprint shows fine but is refused.
    """
    return {
        "encrypted_key": _fernet(secret).encrypt(plain_key.encode()).decode(),
        "key_fingerprint": fingerprint_of(plain_key, secret),
    }


def derived_secret(purpose: bytes, secret: str | None = None) -> bytes:
    """Another secret, made from the one in .env for this purpose, so that no secret is used for two things."""
    # Encrypting works with a secret whose last "=" got lost, so this must too. Extra ones don't matter.
    secret_bytes = urlsafe_b64decode(_read_secret(secret) + "==")
    return HKDF(SHA256(), length=32, salt=None, info=purpose).derive(secret_bytes)


def fingerprint_of(plain_key: str, secret: str | None = None) -> str:
    """Always the same for the same key, unlike the encrypted text. It can't be turned back into the key."""
    return hmac.digest(derived_secret(FINGERPRINT_PURPOSE, secret), plain_key.encode(), "sha256").hex()


def unlock_key(encrypted_key: str, secret: str | None = None) -> str:
    """Decrypt a stored key. Fails if the secret is not the one that locked it."""
    try:
        return _fernet(secret).decrypt(encrypted_key.encode()).decode()
    except InvalidToken as exc:
        raise KeySecretError("This key can't be unlocked with the current secret.") from exc
