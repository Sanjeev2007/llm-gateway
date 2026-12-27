"""Key check: which app is calling, and is its key still working?"""
import asyncio
from collections.abc import Callable
from dataclasses import dataclass
import logging
import math
import time

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.errors import app_deleted, invalid_key, key_cancelled, too_many_wrong_keys
from app.core.key_lock import fingerprint_of
from app.core.tries_count import TriesCount
from app.models import App, GatewayKey

log = logging.getLogger(__name__)

WRONG_KEYS_ALLOWED = 20  # a minute, from one address
KEYS_READ_EVERY = 10  # seconds, at most
REFUSALS_LOGGED_EVERY = 60  # seconds


@dataclass(frozen=True)
class KeyMatch:
    key_id: int
    app_id: int
    app_name: str
    app_deleted: bool
    cancelled: bool
    default_model: str  # the app's, read here so that a request that names no model costs no second lookup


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
        select(
            GatewayKey.id, GatewayKey.app_id, App.name, App.is_deleted, GatewayKey.is_cancelled, App.default_model_name
        )
        .join(App)
        .where(GatewayKey.key_fingerprint == fingerprint_of(plain_key))
    )
    row = found.one_or_none()
    return KeyMatch(*row) if row else None


class KeyLookup:
    """Finds the app's key of each request, and stops asking the database for an address that sends made-up keys."""

    def __init__(
        self, session_factory: async_sessionmaker[AsyncSession], clock: Callable[[], float] = time.monotonic
    ) -> None:
        self._session_factory = session_factory
        self._clock = clock
        self._wrong_keys = TriesCount(WRONG_KEYS_ALLOWED, 60, clock=clock)
        # Fingerprints of keys that are in the database, also cancelled ones. Being in here only means that looking the
        # key up is no waste: whether it still works is always read from the database.
        self._known: set[str] = set()
        self._known_read_at = -math.inf
        self._reading_known = asyncio.Lock()
        self._refused = 0

    async def find(self, plain_key: str | None, address: str) -> KeyMatch | None:
        """The stored key, or None for a missing or made-up one. Refused after too many of those from this address."""
        fingerprint = fingerprint_of(plain_key) if plain_key else None
        if fingerprint in self._known:
            return await self._look_up(plain_key)
        if await self._wrong_keys.start_check(address):
            await self._read_known_keys()
            if fingerprint not in self._known:
                self._count_refusal()
                raise too_many_wrong_keys()
            return await self._look_up(plain_key)
        is_wrong = False
        try:
            key = await self._look_up(plain_key)
            is_wrong = key is None
            if key is not None:
                self._known.add(fingerprint)
            return key
        finally:
            self._wrong_keys.end_check(address, is_wrong=is_wrong)

    async def _look_up(self, plain_key: str | None) -> KeyMatch | None:
        async with self._session_factory() as session:
            return await find_key(session, plain_key)

    async def _read_known_keys(self) -> None:
        """So that a real key the gateway hasn't seen since it started gets through a flood too.

        Cancelled ones as well: their apps are told so, and it's in the request log.
        """
        async with self._reading_known:  # the others of a flood wait for the first one's
            if self._clock() - self._known_read_at < KEYS_READ_EVERY:
                return
            async with self._session_factory() as session:
                fingerprints = select(GatewayKey.key_fingerprint).where(GatewayKey.key_fingerprint.is_not(None))
                self._known.update(await session.scalars(fingerprints))
            self._known_read_at = self._clock()

    def _count_refusal(self) -> None:
        """They aren't saved as requests, so the log says how many there were: one line for all of a minute."""
        if self._refused == 0:
            asyncio.get_running_loop().call_later(REFUSALS_LOGGED_EVERY, self._log_refusals)
        self._refused += 1

    def _log_refusals(self) -> None:
        log.warning("Too many wrong keys: %s requests refused in the last minute.", self._refused)
        self._refused = 0


def check_key(key: KeyMatch | None) -> None:
    """Refuse the request of an app whose key can't be used."""
    if key is None:
        raise invalid_key()
    # Before the key: deleting an app cancels its key too, and "key cancelled" would hide the real reason.
    if key.app_deleted:
        raise app_deleted()
    if key.cancelled:
        raise key_cancelled()
