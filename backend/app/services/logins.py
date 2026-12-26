"""Logins: who is logged in right now, one row per device."""
from datetime import datetime, timedelta
import secrets

from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.dashboard_errors import (
    DashboardError,
    logged_out,
    not_logged_in,
    still_waiting,
    too_many_tries,
    wrong_details,
)
from app.core.passwords import password_matches
from app.core.tries_count import TriesCount
from app.models import DashboardUser, Login

# Unused for longer than this, a login has ended. At exactly 24 hours it still works.
UNUSED_TIME_ALLOWED = timedelta(days=1)


def without_capitals(name: str) -> str:
    """A username or email for counting its tries, where capitals don't count."""
    # As in the database, which makes one letter of each. Python's lower() makes two of "İ", and "İrma" would be
    # a second count for irma's password.
    return "".join(letter.lower()[0] for letter in name)


def _username_count(username: str) -> tuple[str, str]:
    return "username", without_capitals(username)


def _address_count(address: str) -> tuple[str, str]:
    return "address", address


def forget_wrong_passwords(wrong_passwords: TriesCount, username: str) -> None:
    """After the right password, or a new one, this username may be tried again. The count of an address stays."""
    wrong_passwords.clear(_username_count(username))


def seconds_address_waits(wrong_passwords: TriesCount, address: str) -> int:
    """How long nobody can log in from this address, whoever they are. 0: they can."""
    return wrong_passwords.seconds_left(_address_count(address))


def add_login(session: AsyncSession, user_id: int, now: datetime) -> str:
    """Add a login to the caller's transaction. Gives the secret that goes in the cookie."""
    cookie_secret = secrets.token_urlsafe()
    session.add(Login(dashboard_user_id=user_id, cookie_secret=cookie_secret, created_at=now, last_used_at=now))
    return cookie_secret


async def log_in(
    session_factory: async_sessionmaker[AsyncSession],
    wrong_passwords: TriesCount,
    username: str,
    password: str,
    address: str,
    now: datetime,
) -> tuple[DashboardUser, str]:
    """Check the username and password, then add a login. Gives the person and their cookie's secret.

    After too many wrong passwords for this username, or from this address, it's refused without checking any.
    """
    names = (_username_count(username), _address_count(address))
    if seconds := await wrong_passwords.start_check(*names):
        raise too_many_tries(seconds)
    is_wrong = False
    try:
        logged_in = await _check_and_add_login(session_factory, username, password, now)
    except DashboardError as refusal:
        is_wrong = refusal.type == "wrong_details"
        if not is_wrong:  # they wait for approval, and are only told so with the right password
            forget_wrong_passwords(wrong_passwords, username)
        raise
    finally:
        wrong_passwords.end_check(*names, is_wrong=is_wrong)
    forget_wrong_passwords(wrong_passwords, username)
    return logged_in


async def _check_and_add_login(
    session_factory: async_sessionmaker[AsyncSession], username: str, password: str, now: datetime
) -> tuple[DashboardUser, str]:
    async with session_factory() as session:
        found = await session.scalar(
            select(DashboardUser).where(func.lower(DashboardUser.username) == func.lower(username))
        )
    # Slow, so it's done while no database connection is held. Also done when nobody was found,
    # or the quick answer would show that the username doesn't exist.
    matches = await password_matches(password, found.password_hash if found else None)
    if found is None or not matches:
        raise wrong_details()
    if found.status == "waiting":
        raise still_waiting()

    async with session_factory() as session, session.begin():
        # Asked again, because an admin may have removed them, or changed their password, during the check.
        # The lock makes a change that comes now wait until this login is saved, so that it can end it too.
        person = await session.scalar(
            select(DashboardUser)
            .where(
                DashboardUser.id == found.id,
                DashboardUser.password_hash == found.password_hash,
                DashboardUser.status == "approved",
            )
            .with_for_update(read=True)
        )
        if person is None:  # a rejected or removed person gets the same answer, so they can't tell
            raise wrong_details()
        cookie_secret = add_login(session, person.id, now)
    return person, cookie_secret


async def use_login(
    session_factory: async_sessionmaker[AsyncSession],
    cookie_secret: str | None,
    now: datetime,
    *,
    mark_used: bool = True,
) -> DashboardUser:
    """Whose login is this, and is it still good? Refused if not. If it is, it was last used now.

    `mark_used=False` only looks: what the dashboard asks by itself mustn't keep an unused login going.
    """
    if cookie_secret is None:
        raise not_logged_in()
    still_good = (
        Login.cookie_secret == cookie_secret,
        Login.last_used_at >= now - UNUSED_TIME_ALLOWED,
        Login.dashboard_user_id == DashboardUser.id,
        DashboardUser.status.in_(["waiting", "approved"]),
    )
    # To mark it, one statement checks and changes the row, so a login that is deleted meanwhile can't pass or come back.
    statement = (
        update(Login).values(last_used_at=now).returning(DashboardUser) if mark_used else select(DashboardUser)
    )
    async with session_factory() as session, session.begin():
        person = await session.scalar(statement.where(*still_good))
    if person is None:
        raise logged_out()
    return person


async def log_out(session_factory: async_sessionmaker[AsyncSession], cookie_secret: str) -> None:
    """End this one login. The person's other devices stay logged in."""
    async with session_factory() as session, session.begin():
        await session.execute(delete(Login).where(Login.cookie_secret == cookie_secret))


async def end_all_logins(session: AsyncSession, user_id: int) -> None:
    """End every login of this person, in the caller's transaction."""
    await session.execute(delete(Login).where(Login.dashboard_user_id == user_id))
