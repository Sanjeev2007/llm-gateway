"""An app's gateway key: what an admin does with it, and what the app's page shows of it."""
from datetime import datetime
import logging
import re

from sqlalchemy import ColumnElement, and_, select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.dashboard_errors import DashboardError, bad_request, key_unreadable, not_found, out_of_date
from app.core.key_lock import KEY_PREFIX, KeySecretError, lock_key, make_key, unlock_key
from app.models import AuditRecord, DashboardUser, GatewayKey, Request
from app.services.app_lookup import find_app, lock_app
from app.services.audit import add_audit_record

log = logging.getLogger(__name__)

SHORTEST_SEARCH = 3


def _no_working_key() -> DashboardError:
    return not_found("This app has no working key")


def _is_working_key_of(app_id: int) -> ColumnElement[bool]:
    return and_(GatewayKey.app_id == app_id, GatewayKey.is_cancelled.is_(False))


async def _working_key(session: AsyncSession, app_id: int) -> GatewayKey | None:
    return await session.scalar(select(GatewayKey).where(_is_working_key_of(app_id)))


async def add_key(session: AsyncSession, app_id: int, admin_id: int, now: datetime) -> str:
    """Make a key in the caller's transaction, which has locked the app and seen that it has no working key.

    Gives the full key. It's stored encrypted, and the audit only gets its id.
    """
    plain_key = make_key()
    key = GatewayKey(**lock_key(plain_key), app_id=app_id, created_at=now)
    session.add(key)
    await session.flush()  # gives the key its id
    add_audit_record(session, done_by_id=admin_id, action="key_created", when=now, app_id=app_id, gateway_key_id=key.id)
    return plain_key


async def create_key(
    session_factory: async_sessionmaker[AsyncSession], app_id: int, admin_id: int, now: datetime
) -> str:
    """An app without a working key gets one. Gives the full key."""
    async with session_factory() as session, session.begin():
        await lock_app(session, app_id)
        if await _working_key(session, app_id) is not None:
            raise out_of_date("cancel the old key first")
        plain_key = await add_key(session, app_id, admin_id, now)
    return plain_key


def _unlock(key: GatewayKey) -> str | None:
    """The full key, or None if the secret in .env isn't the one that locked it."""
    try:
        return unlock_key(key.encrypted_key)
    except KeySecretError:
        log.warning("Key %s can't be unlocked with the secret in .env, so it can't be shown.", key.id)
        return None


def _look_at(session: AsyncSession, key: GatewayKey, admin_id: int, now: datetime) -> str:
    """The key in full. Its look is saved in the caller's transaction, which has locked the app."""
    plain_key = _unlock(key)
    if plain_key is None:
        raise key_unreadable()
    add_audit_record(
        session, done_by_id=admin_id, action="key_looked_at", when=now, app_id=key.app_id, gateway_key_id=key.id,
    )
    return plain_key


async def show_key(session_factory: async_sessionmaker[AsyncSession], app_id: int, admin_id: int, now: datetime) -> str:
    """The app's working key in full. The look is saved first: a key whose look can't be saved isn't shown."""
    async with session_factory() as session, session.begin():
        await lock_app(session, app_id)
        key = await _working_key(session, app_id)
        if key is None:
            raise _no_working_key()
        plain_key = _look_at(session, key, admin_id, now)
    return plain_key


async def show_request_key(
    session_factory: async_sessionmaker[AsyncSession], request_code: str, admin_id: int, now: datetime
) -> str:
    """The key a request was sent with, in full, also if it was cancelled or its app was deleted since.

    The look is saved first, as for an app's working key.
    """
    async with session_factory() as session, session.begin():
        sent = await session.execute(
            select(Request.id, GatewayKey)
            .outerjoin(GatewayKey, GatewayKey.id == Request.gateway_key_id)
            .where(Request.request_code == request_code)
        )
        row = sent.one_or_none()
        if row is None:
            raise not_found("There is no such request")
        key = row.GatewayKey
        if key is None:
            raise not_found("This request came with an unknown key")
        await find_app(session, key.app_id, lock=True)  # not lock_app, which refuses a deleted app
        plain_key = _look_at(session, key, admin_id, now)
    return plain_key


async def search_keys(
    session_factory: async_sessionmaker[AsyncSession], part: str, admin_id: int, now: datetime
) -> list[dict]:
    """The app of every key that contains this part, cancelled keys and deleted apps too. Never the key itself.

    Each match is saved as a look first: if the looks can't be saved, nothing is answered.
    """
    # Every key starts with "gw_", so neither that nor its end ("w_", "_") says which key is meant.
    if len(re.sub(r"^(g?w)?_", "", part)) < SHORTEST_SEARCH:
        raise bad_request(f"Type at least {SHORTEST_SEARCH} characters of the key, not counting {KEY_PREFIX}")
    async with session_factory() as session, session.begin():
        # The app isn't locked, because nothing about it changes. Saving a look still holds its row for a
        # moment (foreign key), so the looks go in by app: always the same order.
        keys = await session.scalars(select(GatewayKey).order_by(GatewayKey.app_id, GatewayKey.id))
        matches = [key for key in keys if part in (_unlock(key) or "")]
        for key in matches:
            add_audit_record(
                session, done_by_id=admin_id, action="key_looked_at", when=now,
                app_id=key.app_id, gateway_key_id=key.id,
            )
        found = [{"app_id": key.app_id, "cancelled": key.is_cancelled} for key in matches]
    return found


async def cancel_working_key(session: AsyncSession, app_id: int, admin_id: int, now: datetime) -> bool:
    """Cancel the app's key in the caller's transaction, which has locked the app. False if it had no working key."""
    # Sent to the database at once, so that the caller can add a new key next: there can't be two working ones.
    key_id = await session.scalar(
        update(GatewayKey)
        .where(_is_working_key_of(app_id))
        .values(is_cancelled=True)
        .returning(GatewayKey.id)
    )
    if key_id is None:
        return False
    add_audit_record(
        session, done_by_id=admin_id, action="key_cancelled", when=now, app_id=app_id, gateway_key_id=key_id,
    )
    return True


async def check_working_key(session: AsyncSession, app_id: int, seen_key_id: int | None) -> None:
    """Refuse a change that replaces the key, if the admin saw another one than works now (None: saw none).

    The caller's transaction has locked the app.
    """
    key = await _working_key(session, app_id)
    if (key.id if key else None) != seen_key_id:
        raise out_of_date("This app's key changed meanwhile")


async def cancel_key(
    session_factory: async_sessionmaker[AsyncSession], app_id: int, key_id: int, admin_id: int, now: datetime
) -> None:
    """The app's key stops working from the next request on. Nothing new is made.

    `key_id` is the key the admin saw: on an old page that can be another one than the key that works now.
    """
    async with session_factory() as session, session.begin():
        await lock_app(session, app_id)
        key = await _working_key(session, app_id)
        if key is None:
            raise _no_working_key()
        if key.id != key_id:
            raise out_of_date("This key was replaced by a new one")
        await cancel_working_key(session, app_id, admin_id, now)


def key_start(key: GatewayKey) -> str | None:
    """'gw_8f3k…', enough to tell keys apart. None if the key can't be unlocked."""
    plain_key = _unlock(key)
    if plain_key is None:
        return None
    return plain_key[: len(KEY_PREFIX) + 4] + "…"


async def describe_working_key(session: AsyncSession, app_id: int, with_last_look: bool) -> dict | None:
    """The app's working key as its page shows it: only its start. None if there is none."""
    key = await _working_key(session, app_id)
    if key is None:
        return None
    shown = {"id": key.id, "start": key_start(key)}
    if with_last_look:
        looks = await session.execute(
            select(AuditRecord.created_at, DashboardUser.username)
            .join(DashboardUser, DashboardUser.id == AuditRecord.done_by_id)
            # The app is given too, because the audit has an index on it and none on the key.
            .where(
                AuditRecord.app_id == app_id,
                AuditRecord.gateway_key_id == key.id,
                AuditRecord.action == "key_looked_at",
            )
            .order_by(AuditRecord.id.desc())
            .limit(1)
        )
        shown["last_looked_at"], shown["last_looked_by"] = looks.one_or_none() or (None, None)
    return shown


async def list_cancelled_keys(session: AsyncSession, app_id: int) -> list[dict]:
    """The app's cancelled keys, newest first, with who cancelled them and when.

    Both are None for a key without a key_cancelled record, cancelled before there was an audit.
    """
    rows = await session.execute(
        select(GatewayKey, DashboardUser.username, AuditRecord.created_at)
        .outerjoin(
            AuditRecord,
            (AuditRecord.app_id == GatewayKey.app_id)
            & (AuditRecord.gateway_key_id == GatewayKey.id)
            & (AuditRecord.action == "key_cancelled"),
        )
        .outerjoin(DashboardUser, DashboardUser.id == AuditRecord.done_by_id)
        .where(GatewayKey.app_id == app_id, GatewayKey.is_cancelled)
        .order_by(GatewayKey.id.desc())
    )
    return [
        {"id": key.id, "start": key_start(key), "cancelled_by": who, "cancelled_at": when} for key, who, when in rows
    ]
