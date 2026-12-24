"""Logins: who is logged in right now, one row per device."""
from datetime import datetime, timedelta
import secrets

from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.dashboard_errors import logged_out, not_logged_in, still_waiting, wrong_details
from app.core.passwords import password_matches
from app.models import Login, Person

# Unused for longer than this, a login has ended. At exactly 24 hours it still works.
UNUSED_TIME_ALLOWED = timedelta(days=1)


def add_login(session: AsyncSession, username: str, now: datetime) -> str:
    """Add a login to the caller's transaction. Gives its id, which goes in the cookie."""
    login = Login(id=secrets.token_urlsafe(), person=username, logged_in_at=now, last_used_at=now)
    session.add(login)
    return login.id


async def log_in(
    session_factory: async_sessionmaker[AsyncSession], username: str, password: str, now: datetime
) -> tuple[Person, str]:
    """Check the username and password, then add a login. Gives the person and the login's id."""
    async with session_factory() as session:
        found = await session.scalar(select(Person).where(func.lower(Person.username) == func.lower(username)))
    # Slow, so it's done while no database connection is held. Also done when nobody was found,
    # or the quick answer would show that the username doesn't exist.
    matches = await password_matches(password, found.password if found else None)
    if found is None or not matches:
        raise wrong_details()
    if found.status == "waiting":
        raise still_waiting()

    async with session_factory() as session, session.begin():
        # Asked again, because an admin may have removed them, or changed their password, during the check.
        # The lock makes a change that comes now wait until this login is saved, so that it can end it too.
        person = await session.scalar(
            select(Person)
            .where(
                Person.username == found.username,
                Person.password == found.password,
                Person.status == "approved",
            )
            .with_for_update(read=True)
        )
        if person is None:  # a rejected or removed person gets the same answer, so they can't tell
            raise wrong_details()
        login_id = add_login(session, person.username, now)
    return person, login_id


async def use_login(session_factory: async_sessionmaker[AsyncSession], login_id: str | None, now: datetime) -> Person:
    """Who is this login, and is it still good? Refused if not. If it is, it was last used now."""
    if login_id is None:
        raise not_logged_in()
    async with session_factory() as session, session.begin():
        # One statement checks and changes the row, so a login that is deleted meanwhile can't pass or come back.
        person = await session.scalar(
            update(Login)
            .where(
                Login.id == login_id,
                Login.last_used_at >= now - UNUSED_TIME_ALLOWED,
                Login.person == Person.username,
                Person.status.in_(["waiting", "approved"]),
            )
            .values(last_used_at=now)
            .returning(Person)
        )
    if person is None:
        raise logged_out()
    return person


async def log_out(session_factory: async_sessionmaker[AsyncSession], login_id: str) -> None:
    """End this one login. The person's other devices stay logged in."""
    async with session_factory() as session, session.begin():
        await session.execute(delete(Login).where(Login.id == login_id))


async def end_all_logins(session: AsyncSession, username: str) -> None:
    """End every login of this person, in the caller's transaction. Their person row can't go while any remain."""
    await session.execute(delete(Login).where(Login.person == username))
