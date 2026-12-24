"""Developers: who works on which app."""
from datetime import datetime

from sqlalchemy import Text, column, delete, func, select, text, values
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.dashboard_errors import already_taken, bad_request, not_found
from app.models import Developer, DeveloperApp
from app.services.app_lookup import lock_app
from app.services.audit import add_audit_record
from app.services.keys import add_key, cancel_working_key, check_working_key


async def _lock_developers(session: AsyncSession) -> None:
    """One change to developers at a time, until the caller's transaction ends. Reading isn't held up.

    A change to an app locks the app's row first.
    """
    await session.execute(text("LOCK TABLE developers IN SHARE ROW EXCLUSIVE MODE"))


async def add_developers(
    session: AsyncSession, app_id: int, typed: list[tuple[str, str]], admin: str, now: datetime
) -> None:
    """Link developers, typed as (name, email), to an app. The caller's transaction already holds the app's row.

    An email that is already a developer's links that developer, and their name becomes the typed one.
    Someone who is already on the app is refused.
    """
    await _lock_developers(session)
    form = values(column("name", Text), column("email", Text), name="form").data(typed)
    # The database decides which emails are the same: Python has another idea of capitals, for letters like "İ".
    simple_email = func.lower(form.c.email)
    query = (
        select(form.c.name, form.c.email, simple_email.label("simple_email"), Developer, DeveloperApp.app_id)
        .select_from(form)
        .outerjoin(Developer, func.lower(Developer.email) == simple_email)
        .outerjoin(DeveloperApp, (DeveloperApp.developer_id == Developer.id) & (DeveloperApp.app_id == app_id))
    )
    rows = (await session.execute(query)).all()
    if len({row.simple_email for row in rows}) < len(rows):
        raise bad_request("developers: the same email is there twice")

    developers = []
    for name, email, _, developer, already_on_app in rows:
        if already_on_app is not None:
            raise already_taken(f"{developer.name} is already on this app")
        if developer is None:
            developer = Developer(name=name, email=email)
            session.add(developer)
        elif developer.name != name:
            add_audit_record(
                session, who=admin, what="developer name changed", when=now,
                developer_name=developer.name, developer_email=developer.email,
                old_value=developer.name, new_value=name,
            )
            developer.name = name
        developers.append(developer)
    await session.flush()  # gives the new ones their ids
    for developer in developers:
        session.add(DeveloperApp(developer_id=developer.id, app_id=app_id))
        add_audit_record(
            session, who=admin, what="developer added", when=now, app_id=app_id,
            developer_name=developer.name, developer_email=developer.email,
        )


async def list_developers(session: AsyncSession, app_id: int) -> list[dict]:
    """Who works on the app now, as the dashboard shows them."""
    developers = await session.scalars(
        select(Developer)
        .join(DeveloperApp)
        .where(DeveloperApp.app_id == app_id)
        .order_by(Developer.name, Developer.id)
    )
    return [{"id": d.id, "name": d.name, "email": d.email} for d in developers]


async def add_developer(
    session_factory: async_sessionmaker[AsyncSession],
    *,
    app_id: int,
    name: str,
    email: str,
    admin: str,
    now: datetime,
) -> list[dict]:
    """Add one developer to an app (see add_developers). Gives everyone who is on it then."""
    async with session_factory() as session, session.begin():
        await lock_app(session, app_id)
        await add_developers(session, app_id, [(name, email)], admin, now)
        return await list_developers(session, app_id)


async def take_developers_off(session: AsyncSession, app_id: int, developer_ids: list[int] | None) -> list[Developer]:
    """Unlink these developers, or everyone (None), from an app. The caller's transaction already holds its row.

    Gives the ones who were on it, as they were. Those now on no app are dropped: only the audit keeps them.
    """
    await _lock_developers(session)
    on_the_app = select(Developer).join(DeveloperApp).where(DeveloperApp.app_id == app_id)
    if developer_ids is not None:
        on_the_app = on_the_app.where(Developer.id.in_(developer_ids))
    taken_off = list(await session.scalars(on_the_app))
    ids = [developer.id for developer in taken_off]
    await session.execute(
        delete(DeveloperApp).where(DeveloperApp.app_id == app_id, DeveloperApp.developer_id.in_(ids))
    )
    on_another_app = select(DeveloperApp.developer_id).where(DeveloperApp.developer_id == Developer.id).exists()
    await session.execute(delete(Developer).where(Developer.id.in_(ids), ~on_another_app))
    return taken_off


async def remove_developer(
    session_factory: async_sessionmaker[AsyncSession],
    app_id: int,
    developer_id: int,
    seen_key_id: int | None,
    admin: str,
    now: datetime,
) -> tuple[list[dict], bool]:
    """Take a developer off an app and replace its key, because they still have the old one.

    Gives who is still on the app, and whether a new key was made: an app without a working key gets none.
    `seen_key_id` is the working key the admin was told about: if it changed, nobody is removed.
    """
    async with session_factory() as session, session.begin():
        await lock_app(session, app_id)
        taken_off = await take_developers_off(session, app_id, [developer_id])
        if not taken_off:
            raise not_found("This developer isn't on this app")
        await check_working_key(session, app_id, seen_key_id)
        add_audit_record(
            session, who=admin, what="developer removed", when=now, app_id=app_id,
            developer_name=taken_off[0].name, developer_email=taken_off[0].email,
        )
        had_working_key = await cancel_working_key(session, app_id, admin, now)
        if had_working_key:
            await add_key(session, app_id, admin, now)
        return await list_developers(session, app_id), had_working_key


async def change_email(
    session_factory: async_sessionmaker[AsyncSession], developer_id: int, email: str, admin: str, now: datetime
) -> Developer:
    """Change a developer's email, which is stored once, so every app they're on shows the new one."""
    async with session_factory() as session, session.begin():
        await _lock_developers(session)
        developer = await session.get(Developer, developer_id)
        if developer is None:
            raise not_found("There is no such developer")
        if developer.email != email:
            add_audit_record(
                session, who=admin, what="developer email changed", when=now,
                developer_name=developer.name, developer_email=developer.email,
                old_value=developer.email, new_value=email,
            )
            developer.email = email
            try:
                await session.flush()  # the unique index decides
            except IntegrityError:
                raise already_taken("another developer has this email")
    return developer
