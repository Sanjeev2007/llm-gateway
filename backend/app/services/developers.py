"""Developers: who works on which app."""
from datetime import datetime

from sqlalchemy import Text, column, delete, func, select, text, values
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.dashboard_errors import already_taken, bad_request, not_found
from app.models import AppDeveloper, Developer
from app.services.app_lookup import lock_app
from app.services.audit import add_audit_record
from app.services.keys import add_key, cancel_working_key, check_working_key

EMAIL_TAKEN = "another developer has this email"
NO_DEVELOPER = "There is no such developer"


async def lock_developers(session: AsyncSession) -> None:
    """One change to developers at a time, until the caller's transaction ends. Reading isn't held up.

    A change to an app locks the app's row first.
    """
    await session.execute(text("LOCK TABLE developers IN SHARE ROW EXCLUSIVE MODE"))


async def add_developers(
    session: AsyncSession, app_id: int, typed: list[tuple[str, str]], admin_id: int, now: datetime
) -> None:
    """Link developers, typed as (name, email), to an app. The caller's transaction already holds the app's row.

    An email that is already a developer's, also one who is on no app, links that developer, and their name
    becomes the typed one.
    Someone who is already on the app is refused.
    """
    await lock_developers(session)
    form = values(column("name", Text), column("email", Text), name="form").data(typed)
    # The database decides which emails are the same: Python has another idea of capitals, for letters like "İ".
    simple_email = func.lower(form.c.email)
    query = (
        select(form.c.name, form.c.email, simple_email.label("simple_email"), Developer, AppDeveloper.app_id)
        .select_from(form)
        .outerjoin(Developer, func.lower(Developer.email) == simple_email)
        .outerjoin(AppDeveloper, (AppDeveloper.developer_id == Developer.id) & (AppDeveloper.app_id == app_id))
    )
    rows = (await session.execute(query)).all()
    if len({row.simple_email for row in rows}) < len(rows):
        raise bad_request("developers: the same email is there twice")

    developers = []
    for name, email, _, developer, already_on_app in rows:
        if already_on_app is not None:
            raise already_taken(f"{developer.name} is already on this app")
        if developer is None:
            developer = Developer(name=name, email=email, created_at=now)
            session.add(developer)
        elif developer.name != name:
            add_audit_record(
                session, done_by_id=admin_id, action="developer_name_changed", when=now,
                developer_id=developer.id, old_value=developer.name, new_value=name,
            )
            developer.name = name
        developers.append(developer)
    await session.flush()  # gives the new ones their ids
    for developer in developers:
        session.add(AppDeveloper(app_id=app_id, developer_id=developer.id, created_at=now))
        add_audit_record(
            session, done_by_id=admin_id, action="developer_added", when=now, app_id=app_id,
            developer_id=developer.id,
        )


def describe_developer(developer: Developer) -> dict:
    """A developer as the dashboard reads them."""
    return {"id": developer.id, "name": developer.name, "email": developer.email}


async def list_developers(session: AsyncSession, app_id: int) -> list[dict]:
    """Who works on the app now, as the dashboard shows them."""
    developers = await session.scalars(
        select(Developer)
        .join(AppDeveloper)
        .where(AppDeveloper.app_id == app_id)
        .order_by(Developer.name, Developer.id)
    )
    return [describe_developer(developer) for developer in developers]


async def add_developer(
    session_factory: async_sessionmaker[AsyncSession],
    *,
    app_id: int,
    name: str,
    email: str,
    admin_id: int,
    now: datetime,
) -> list[dict]:
    """Add one developer to an app (see add_developers). Gives everyone who is on it then."""
    async with session_factory() as session, session.begin():
        await lock_app(session, app_id)
        await add_developers(session, app_id, [(name, email)], admin_id, now)
        return await list_developers(session, app_id)


async def take_developers_off(session: AsyncSession, app_id: int, developer_id: int | None) -> bool:
    """Unlink this developer, or everyone (None), from an app. The caller's transaction already holds its row.

    Gives whether anyone was on it. Someone now on no app stays a developer, so the same email finds them again.
    """
    await lock_developers(session)
    links = delete(AppDeveloper).where(AppDeveloper.app_id == app_id)
    if developer_id is not None:
        links = links.where(AppDeveloper.developer_id == developer_id)
    return (await session.execute(links)).rowcount > 0


async def remove_developer(
    session_factory: async_sessionmaker[AsyncSession],
    app_id: int,
    developer_id: int,
    seen_key_id: int | None,
    admin_id: int,
    now: datetime,
) -> tuple[list[dict], bool]:
    """Take a developer off an app and replace its key, because they still have the old one.

    Gives who is still on the app, and whether a new key was made: an app without a working key gets none.
    `seen_key_id` is the working key the admin was told about: if it changed, nobody is removed.
    """
    async with session_factory() as session, session.begin():
        await lock_app(session, app_id)
        if not await take_developers_off(session, app_id, developer_id):
            raise not_found("This developer isn't on this app")
        await check_working_key(session, app_id, seen_key_id)
        add_audit_record(
            session, done_by_id=admin_id, action="developer_removed", when=now, app_id=app_id,
            developer_id=developer_id,
        )
        had_working_key = await cancel_working_key(session, app_id, admin_id, now)
        if had_working_key:
            await add_key(session, app_id, admin_id, now)
        return await list_developers(session, app_id), had_working_key


async def change_email(
    session_factory: async_sessionmaker[AsyncSession], developer_id: int, email: str, admin_id: int, now: datetime
) -> Developer:
    """Change a developer's email, which is stored once, so every app they're on shows the new one."""
    async with session_factory() as session, session.begin():
        await lock_developers(session)
        developer = await session.get(Developer, developer_id)
        if developer is None:
            raise not_found(NO_DEVELOPER)
        if developer.email != email:
            add_audit_record(
                session, done_by_id=admin_id, action="developer_email_changed", when=now,
                developer_id=developer.id, old_value=developer.email, new_value=email,
            )
            developer.email = email
            try:
                await session.flush()  # the unique index decides
            except IntegrityError:
                raise already_taken(EMAIL_TAKEN)
    return developer


async def email_problem(session: AsyncSession, developer_id: int, email: str) -> str | None:
    """What Save would say about this email for this developer, or nothing. It only reads: Save still decides."""
    if await session.get(Developer, developer_id) is None:
        raise not_found(NO_DEVELOPER)
    # The same emails as the unique index takes for the same.
    other = select(Developer.id).where(func.lower(Developer.email) == func.lower(email), Developer.id != developer_id)
    return EMAIL_TAKEN if await session.scalar(other.limit(1)) is not None else None
