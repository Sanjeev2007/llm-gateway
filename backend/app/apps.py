"""Apps: what an admin does to them."""
from datetime import datetime
from decimal import Decimal

from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.app_names import check_name_allowed, check_old_names, name_taken
from app.audit import add_audit_record
from app.budgets import add_budgets
from app.developers import add_developers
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
    developers: dict[str, str],
    amounts: dict[str, tuple[Decimal, Decimal | None]],
    admin: str,
    now: datetime,
) -> App:
    """Add an app with its developers (names by email) and budgets (see add_budgets). It has no key yet."""
    async with session_factory() as session, session.begin():
        app = await save_app(session, name, **limits)
        add_audit_record(session, who=admin, what="app added", when=now, app_id=app.id)
        await add_developers(session, app.id, developers, admin, now)
        await add_budgets(session, app.id, amounts, now.date())
    return app
