"""Logins: who is logged in right now, one row per device."""
from datetime import datetime
import secrets

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.dashboard_errors import logged_out, still_waiting, wrong_details
from app.models import Login, Person
from app.passwords import password_matches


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


async def find_logged_in_person(session_factory: async_sessionmaker[AsyncSession], login_id: str) -> Person:
    if "\x00" in login_id:  # the database can't even look for a zero byte
        raise logged_out()
    async with session_factory() as session:
        person = await session.scalar(select(Person).join(Login).where(Login.id == login_id))
    if person is None:
        raise logged_out()
    return person
