"""Key check: which app is calling, and is its key still working?"""
from dataclasses import dataclass
import hmac
import logging

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import app_deleted, invalid_key, key_cancelled
from app.core.key_lock import KeySecretError, unlock_key
from app.models import App, Key

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class KeyMatch:
    key_id: int
    app_id: int
    app_name: str
    app_deleted: bool
    cancelled: bool


def key_from_header(authorization: str | None) -> str | None:
    """'Bearer gw_...' -> 'gw_...', the header OpenAI's own libraries send."""
    scheme, _, value = (authorization or "").partition(" ")
    if scheme.lower() != "bearer":
        return None
    return value.strip() or None


async def find_key(session: AsyncSession, plain_key: str | None) -> KeyMatch | None:
    """Find the stored key that matches, or None for a missing or made-up key.

    Stored keys are encrypted and the same key never encrypts to the same text
    twice, so the database can't look one up. Every key is unlocked and compared.
    """
    if not plain_key:
        return None

    rows = await session.execute(select(Key.id, Key.app_id, Key.key, Key.cancelled, App.name, App.is_deleted).join(App))
    for key_id, app_id, locked, cancelled, app_name, deleted in rows:
        try:
            stored = unlock_key(locked)
        except KeySecretError:
            log.warning("Key %s can't be unlocked with the secret in .env, so it was skipped.", key_id)
            continue
        if hmac.compare_digest(stored.encode(), plain_key.encode()):
            return KeyMatch(
                key_id=key_id, app_id=app_id, app_name=app_name, app_deleted=deleted, cancelled=cancelled
            )
    return None


def check_key(key: KeyMatch | None) -> None:
    """Refuse the request of an app whose key can't be used."""
    if key is None:
        raise invalid_key()
    # Before the key: deleting an app cancels its key too, and "key cancelled" would hide the real reason.
    if key.app_deleted:
        raise app_deleted()
    if key.cancelled:
        raise key_cancelled()
