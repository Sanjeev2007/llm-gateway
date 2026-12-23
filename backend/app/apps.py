"""Apps: what an admin does to them."""
from datetime import datetime
from decimal import Decimal

from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.app_lookup import lock_app
from app.app_names import check_name_allowed, check_old_names, name_taken
from app.audit import add_audit_record
from app.budgets import add_budgets
from app.developers import add_developers, list_developers, take_developers_off
from app.keys import cancel_working_key
from app.models import App


async def save_app(session: AsyncSession, name: str, **limits: int) -> App:
    """Save an app in the caller's transaction, if its name is free. Limits left out get the database's defaults."""
    await check_name_allowed(session, name)
    # The unique index decides, so of two admins adding one name at once, one is refused.
    app = await session.scalar(
        insert(App).values(name=name, **limits).on_conflict_do_nothing().returning(App)
    )
    if app is None:
        raise name_taken()
    await check_old_names(session, app.id)
    return app


async def add_app(
    session_factory: async_sessionmaker[AsyncSession],
    *,
    name: str,
    limits: dict[str, int],
    developers: list[tuple[str, str]],
    amounts: dict[str, tuple[Decimal, Decimal | None]],
    admin: str,
    now: datetime,
) -> App:
    """Add an app with its developers (see add_developers) and budgets (see add_budgets). It has no key yet."""
    async with session_factory() as session, session.begin():
        app = await save_app(session, name, **limits)
        add_audit_record(session, who=admin, what="app added", when=now, app_id=app.id)
        await add_developers(session, app.id, developers, admin, now)
        await add_budgets(session, app.id, amounts, now.date())
    return app


async def rename_app(
    session_factory: async_sessionmaker[AsyncSession], app_id: int, name: str, admin: str, now: datetime
) -> App:
    """Give an app a new name. Its old names stay taken for other apps, and old request IDs keep them."""
    async with session_factory() as session, session.begin():
        app = await lock_app(session, app_id)
        if app.name != name:
            await check_name_allowed(session, name)
            add_audit_record(
                session, who=admin, what="app renamed", when=now, app_id=app.id,
                old_value=app.name, new_value=name,
            )
            app.name = name
            try:
                await session.flush()  # the unique index decides, as when an app is added
            except IntegrityError:
                raise name_taken()
            await check_old_names(session, app.id)
    return app


async def delete_app(session_factory: async_sessionmaker[AsyncSession], app_id: int, admin: str, now: datetime) -> None:
    """Mark an app deleted, for good. It's kept, so that its old requests still show its name.

    Its key is cancelled and its developers are taken off. Its budgets stop topping up because it's deleted.
    """
    async with session_factory() as session, session.begin():
        app = await lock_app(session, app_id)
        app.deleted = True
        add_audit_record(session, who=admin, what="app deleted", when=now, app_id=app_id)
        # No "developer removed" records: that the app was deleted already says it.
        on_the_app = await list_developers(session, app_id)
        await take_developers_off(session, app_id, [developer["id"] for developer in on_the_app])
        await cancel_working_key(session, app_id, admin, now)
