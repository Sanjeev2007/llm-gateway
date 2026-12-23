"""Developers: who works on which app."""
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.app_lookup import lock_app
from app.audit import add_audit_record
from app.dashboard_errors import already_taken, not_found
from app.models import Developer, DeveloperApp


async def _find_or_save(session: AsyncSession, names_by_email: dict[str, str]) -> list[Developer]:
    """The developers with these emails, locked until the caller's transaction ends. Unknown ones are saved."""
    # The known ones are locked by id first, the order every change uses, or two could wait for each other forever.
    await session.execute(
        select(Developer.id)
        .where(func.lower(Developer.email).in_([func.lower(email) for email in names_by_email]))
        .order_by(Developer.id)
        .with_for_update()
    )
    # New ones always go in by email, for the same reason.
    emails = sorted(names_by_email, key=str.casefold)
    new = insert(Developer).values([{"name": names_by_email[email], "email": email} for email in emails])
    found = await session.scalars(
        # "Changing" a known email to itself gives its row back, also when someone else saved it a moment ago.
        new.on_conflict_do_update(
            index_elements=[func.lower(Developer.email)], set_={"email": Developer.email}
        ).returning(Developer)
    )
    return list(found)


async def add_developers(
    session: AsyncSession, app_id: int, names_by_email: dict[str, str], admin: str, now: datetime
) -> None:
    """Link developers to an app, in the caller's transaction, which already holds the app's row.

    An email that is already a developer's links that developer, and their name becomes the typed one.
    Someone who is already on the app is refused.
    """
    # Capitals don't count, so a developer's saved email can differ from the typed one.
    typed_names = {email.casefold(): name for email, name in names_by_email.items()}
    developers = await _find_or_save(session, names_by_email)
    # Asked after they're locked, so that an email someone is just changing can't slip past.
    already_on_it = await session.scalar(
        select(Developer.name)
        .join(DeveloperApp)
        .where(DeveloperApp.app_id == app_id, Developer.id.in_([developer.id for developer in developers]))
        .limit(1)
    )
    if already_on_it is not None:
        raise already_taken(f"{already_on_it} is already on this app")
    for developer in developers:
        typed_name = typed_names[developer.email.casefold()]
        if developer.name != typed_name:
            add_audit_record(
                session, who=admin, what="developer name changed", when=now,
                developer_name=developer.name, developer_email=developer.email,
                old_value=developer.name, new_value=typed_name,
            )
            developer.name = typed_name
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
        await add_developers(session, app_id, {email: name}, admin, now)
        return await list_developers(session, app_id)


async def change_email(
    session_factory: async_sessionmaker[AsyncSession], developer_id: int, email: str, admin: str, now: datetime
) -> Developer:
    """Change a developer's email, which is stored once, so every app they're on shows the new one."""
    async with session_factory() as session, session.begin():
        developer = await session.get(Developer, developer_id, with_for_update=True)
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
                await session.flush()  # the unique index decides, so also of two changes at once only one gets it
            except IntegrityError:
                raise already_taken("another developer has this email")
    return developer
