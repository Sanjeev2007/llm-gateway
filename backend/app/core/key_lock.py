"""Gateway keys: make one, lock it, unlock it.

Keys are stored locked (encrypted), not hashed, so an admin
can see a key any time. The secret lives in .env as GATEWAY_KEY_SECRET.
"""
import os
import secrets

from cryptography.fernet import Fernet, InvalidToken

KEY_PREFIX = "gw_"  # shows at a glance that it is a gateway key, not a provider's key
SECRET_ENV_NAME = "GATEWAY_KEY_SECRET"


class KeySecretError(Exception):
    """The .env secret is missing or not a valid secret."""


def make_key() -> str:
    """A new random gateway key, e.g. gw_k3J9..."""
    return KEY_PREFIX + secrets.token_urlsafe(32)


def _fernet(secret: str | None = None) -> Fernet:
    value = secret if secret is not None else os.environ.get(SECRET_ENV_NAME)
    if not value:
        raise KeySecretError(
            f"{SECRET_ENV_NAME} is not set in .env. Make one with:\n"
            '  uv run python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"'
        )
    try:
        return Fernet(value.encode())
    except (ValueError, TypeError) as exc:
        raise KeySecretError(f"{SECRET_ENV_NAME} is not a valid secret: {exc}") from exc


def check_secret() -> None:
    """Raise KeySecretError if the secret in .env is missing or not valid."""
    _fernet()


def lock_key(plain_key: str, secret: str | None = None) -> str:
    """Encrypt a key for storing in the database."""
    return _fernet(secret).encrypt(plain_key.encode()).decode()


def unlock_key(locked_key: str, secret: str | None = None) -> str:
    """Decrypt a stored key. Fails if the secret is not the one that locked it."""
    try:
        return _fernet(secret).decrypt(locked_key.encode()).decode()
    except InvalidToken as exc:
        raise KeySecretError("This key can't be unlocked with the current secret.") from exc
