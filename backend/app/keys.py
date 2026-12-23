"""An app's gateway key: what an admin does with it."""
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.app_lookup import lock_app
from app.audit import add_audit_record
from app.dashboard_errors import out_of_date
from app.key_lock import lock_key, make_key
from app.models import Key


async def _working_key(session: AsyncSession, app_id: int) -> Key | None:
    return await session.scalar(select(Key).where(Key.app_id == app_id, Key.cancelled.is_(False)))


async def add_key(session: AsyncSession, app_id: int, admin: str, now: datetime) -> str:
    """Make a key in the caller's transaction, which has locked the app and seen that it has no working key.

    Gives the full key. It's stored encrypted, and the audit only gets its id.
    """
    plain_key = make_key()
    key = Key(key=lock_key(plain_key), app_id=app_id)
    session.add(key)
    await session.flush()  # gives the key its id
    add_audit_record(session, who=admin, what="key created", when=now, app_id=app_id, key_id=key.id)
    return plain_key


async def create_key(session_factory: async_sessionmaker[AsyncSession], app_id: int, admin: str, now: datetime) -> str:
    """An app without a working key gets one. Gives the full key."""
    async with session_factory() as session, session.begin():
        await lock_app(session, app_id)
        if await _working_key(session, app_id) is not None:
            raise out_of_date("cancel the old key first")
        plain_key = await add_key(session, app_id, admin, now)
    return plain_key
