"""Developers: who works on which app."""
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.audit import add_audit_record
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
    """
    # Capitals don't count, so a developer's saved email can differ from the typed one.
    typed_names = {email.casefold(): name for email, name in names_by_email.items()}
    for developer in await _find_or_save(session, names_by_email):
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
