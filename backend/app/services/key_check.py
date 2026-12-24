"""Key check: which app is calling, and is its key still working?"""
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import app_deleted, invalid_key, key_cancelled
from app.core.key_lock import fingerprint_of
from app.models import App, GatewayKey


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

    It's found by its fingerprint, so no stored key is unlocked. How long the lookup takes says nothing about
    the keys: without the secret, nobody can choose the fingerprint they try.
    """
    if not plain_key:
        return None
    found = await session.execute(
        # In the order of KeyMatch.
        select(GatewayKey.id, GatewayKey.app_id, App.name, App.is_deleted, GatewayKey.is_cancelled)
        .join(App)
        .where(GatewayKey.key_fingerprint == fingerprint_of(plain_key))
    )
    row = found.one_or_none()
    return KeyMatch(*row) if row else None


def check_key(key: KeyMatch | None) -> None:
    """Refuse the request of an app whose key can't be used."""
    if key is None:
        raise invalid_key()
    # Before the key: deleting an app cancels its key too, and "key cancelled" would hide the real reason.
    if key.app_deleted:
        raise app_deleted()
    if key.cancelled:
        raise key_cancelled()
