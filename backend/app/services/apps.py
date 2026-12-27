"""Apps: what an admin does to them."""
from datetime import datetime
from decimal import Decimal

from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.clock import Clock
from app.models import App
from app.services.app_budgets import add_budgets
from app.services.app_lookup import lock_app
from app.services.app_names import check_name_allowed, check_old_names, name_taken
from app.services.audit import add_audit_record
from app.services.developers import add_developers, take_developers_off
from app.services.keys import cancel_working_key

# Each limit by the name the dashboard uses: the app's column, and how the audit says a value of it.
LIMITS = {
    "requests_per_minute": ("max_requests_per_minute", "{:,} request{s} a minute"),
    "tokens_per_minute": ("max_tokens_per_minute", "{:,} token{s} a minute"),
    "max_running": ("max_running_requests", "{:,} running at once"),
}


def _in_words(words: str, value: int) -> str:
    return words.format(value, s="" if value == 1 else "s")


def describe_limits(app: App) -> dict[str, int]:
    """The app's three limits as the dashboard reads them."""
    return {name: getattr(app, column) for name, (column, _) in LIMITS.items()}


async def save_app(session: AsyncSession, name: str, now: datetime, **columns: int | str) -> App:
    """Save an app in the caller's transaction, if its name is free. Columns left out get the database's defaults."""
    await check_name_allowed(session, name)
    # The unique index decides, so of two admins adding one name at once, one is refused.
    app = await session.scalar(
        insert(App).values(name=name, created_at=now, **columns).on_conflict_do_nothing().returning(App)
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
    default_model: str,
    admin_id: int,
    now: datetime,
) -> App:
    """Add an app with its developers (see add_developers) and budgets (see add_budgets). It has no key yet."""
    async with session_factory() as session, session.begin():
        app = await save_app(session, name, now, default_model_name=default_model, **limits)
        add_audit_record(session, done_by_id=admin_id, action="app_added", when=now, app_id=app.id)
        await add_developers(session, app.id, developers, admin_id, now)
        await add_budgets(session, app.id, amounts, now)
    return app


async def rename_app(
    session_factory: async_sessionmaker[AsyncSession], app_id: int, name: str, admin_id: int, now: datetime
) -> App:
    """Give an app a new name. Its old names stay taken for other apps, and old request IDs keep them."""
    async with session_factory() as session, session.begin():
        app = await lock_app(session, app_id)
        if app.name != name:
            await check_name_allowed(session, name)
            add_audit_record(
                session, done_by_id=admin_id, action="app_renamed", when=now, app_id=app.id,
                old_value=app.name, new_value=name,
            )
            app.name = name
            try:
                await session.flush()  # the unique index decides, as when an app is added
            except IntegrityError:
                raise name_taken()
            await check_old_names(session, app.id)
    return app


async def set_limits(
    session_factory: async_sessionmaker[AsyncSession],
    app_id: int,
    changes: dict[str, int],
    admin_id: int,
    now: datetime,
) -> dict[str, int]:
    """Change these limits of an app, with one audit record for each new value. Gives all three as saved.

    Only what's in `changes` is touched, so an old page can't undo another admin's change.
    """
    async with session_factory() as session, session.begin():
        app = await lock_app(session, app_id)
        for name, (column, words) in LIMITS.items():
            old, new = getattr(app, column), changes.get(name)
            if new is not None and new != old:
                add_audit_record(
                    session, done_by_id=admin_id, action="limit_changed", when=now, app_id=app_id,
                    old_value=_in_words(words, old), new_value=_in_words(words, new),
                )
                setattr(app, column, new)
    return describe_limits(app)


async def set_default_model(
    session_factory: async_sessionmaker[AsyncSession], app_id: int, model: str, admin_id: int, clock: Clock
) -> str:
    """Change the model that the app's requests get when they name none."""
    async with session_factory() as session, session.begin():
        app = await lock_app(session, app_id)
        if app.default_model_name != model:
            # The time is taken now that the app is locked: a request's page reads from it which default it had.
            add_audit_record(
                session, done_by_id=admin_id, action="default_model_changed", when=clock.now(), app_id=app_id,
                old_value=app.default_model_name, new_value=model,
            )
            app.default_model_name = model
    return model


async def delete_app(
    session_factory: async_sessionmaker[AsyncSession], app_id: int, admin_id: int, now: datetime
) -> None:
    """Mark an app deleted, for good. It's kept, so that its old requests still show its name.

    Its key is cancelled and its developers are taken off. Its budgets stop topping up because it's deleted.
    """
    async with session_factory() as session, session.begin():
        app = await lock_app(session, app_id)
        app.is_deleted = True
        add_audit_record(session, done_by_id=admin_id, action="app_deleted", when=now, app_id=app_id)
        # No developer_removed records: that the app was deleted already says it.
        await take_developers_off(session, app_id, None)
        await cancel_working_key(session, app_id, admin_id, now)
