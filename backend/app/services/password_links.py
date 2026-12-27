"""Forgot password: a link by email, with which a person sets a new password without logging in.

The link's token says whose it is and until when, and carries a signature that is made with their current password's
hash. So it works once without being saved anywhere: any new password makes every earlier signature wrong.
"""
from datetime import datetime, timedelta
import hmac
import re

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.dashboard_errors import bad_request, out_of_date
from app.core.key_lock import derived_secret
from app.core.passwords import hash_password, password_matches
from app.models import DashboardUser
from app.services.emails import Emails
from app.services.people import change_password

LINK_WORKS_FOR = timedelta(hours=1)
LINK_PURPOSE = b"llm-gateway: link to set a new password"
# "person's id.until when.signature". Any 9 digits fit the database's integer.
TOKEN_SHAPE = re.compile(r"([0-9]{1,9})\.([0-9]{1,10})\.[0-9a-f]{64}")

# A removed or blocked person can't get back in this way.
MAY_SET_ONE = DashboardUser.status.in_(("waiting", "approved"))


def _make_token(person: DashboardUser, works_until: int) -> str:
    # The secret from .env is in it too, or whoever sees a copy of the database could make a link for everyone.
    says = f"{person.id}.{works_until}"
    signature = hmac.digest(derived_secret(LINK_PURPOSE), f"{says}.{person.password_hash}".encode(), "sha256")
    return f"{says}.{signature.hex()}"


async def send_link(
    emails: Emails, session_factory: async_sessionmaker[AsyncSession], email: str, dashboard_url: str, now: datetime
) -> None:
    """Email a link to the person with this email, if there is one. Whoever asked isn't told which."""
    async with session_factory() as session:
        person = await session.scalar(
            select(DashboardUser).where(func.lower(DashboardUser.email) == func.lower(email), MAY_SET_ONE)
        )
    if person is None:
        return
    # Anyone can sign up with someone else's email and a sentence with a web address as their username. So it's only
    # mailed once an admin has seen and approved it.
    whose = person.username if person.status == "approved" else "your account"
    token = _make_token(person, int((now + LINK_WORKS_FOR).timestamp()))
    await emails.send(
        person.email,  # as they signed up with it, never as it was typed now
        "Set a new password",
        f"Someone asked for a new password for {whose} on the LLM Gateway dashboard.\n\n"
        # Behind a "#", which browsers don't send: so the token is in no server's log.
        f"Set it here: {dashboard_url}/new-password#{token}\n\n"
        "The link works once, for one hour. If it wasn't you who asked, do nothing: your password stays as it is.\n",
    )


async def _person_of(session: AsyncSession, token: str, now: datetime, *, lock: bool = False) -> DashboardUser:
    """Whose link is this? Refused if it's made up, too old or used, always in the same words."""
    if parts := TOKEN_SHAPE.fullmatch(token):
        person_id, works_until = int(parts[1]), int(parts[2])
        query = select(DashboardUser).where(DashboardUser.id == person_id, MAY_SET_ONE)
        person = await session.scalar(query.with_for_update(key_share=True) if lock else query)
        if (
            person is not None
            and hmac.compare_digest(token, _make_token(person, works_until))
            and now.timestamp() <= works_until
        ):
            return person
    raise out_of_date("This link no longer works. Ask for a new one.")


async def set_password(
    session_factory: async_sessionmaker[AsyncSession], token: str, password: str, now: datetime
) -> str:
    """The person of this link gets a new password, not the one they have, and all their logins end. Gives their
    username."""
    # Before the slow hashing, or made-up links could keep the gateway busy.
    async with session_factory() as session:
        person = await _person_of(session, token, now)
    # Both are slow, so before the lock. The link still works after this refusal.
    if await password_matches(password, person.password_hash):
        raise bad_request("That's your current password. Choose a new one.")
    password_hash = await hash_password(password)
    async with session_factory() as session, session.begin():
        # Asked again under the lock: of two clicks at the same moment, the second finds the password changed.
        person = await _person_of(session, token, now, lock=True)
        await change_password(session, person, password_hash, "password_reset", person.id, now)
    return person.username
