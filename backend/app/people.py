"""People: everyone with a dashboard account."""
from datetime import datetime

from sqlalchemy import select, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.dashboard_errors import already_taken
from app.logins import add_login
from app.models import Person
from app.passwords import hash_password


async def sign_up(
    session_factory: async_sessionmaker[AsyncSession], username: str, password: str, email: str, now: datetime
) -> tuple[Person, str]:
    """Add a person and log them in. Gives the person and the login's id.

    The first one ever is an approved admin, everyone after waits as a viewer.
    """
    password_hash = await hash_password(password)  # slow, so before the lock
    async with session_factory() as session, session.begin():
        # One sign-up at a time, or two "first" people could both become admin. Reading isn't held up.
        await session.execute(text("LOCK TABLE people IN SHARE ROW EXCLUSIVE MODE"))
        is_first = await session.scalar(select(Person.username).limit(1)) is None
        person = await session.scalar(
            insert(Person)
            .values(
                username=username,
                email=email,
                password=password_hash,
                role="admin" if is_first else "viewer",
                status="approved" if is_first else "waiting",
                signed_up_at=now,
            )
            # The unique indexes decide what's taken, so capitals don't count.
            .on_conflict_do_nothing()
            .returning(Person)
        )
        if person is None:
            raise already_taken()
        login_id = add_login(session, person.username, now)
    return person, login_id
