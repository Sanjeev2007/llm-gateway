"""People: everyone with a dashboard account."""
from datetime import datetime

from sqlalchemy import Row, and_, func, or_, select, text
from sqlalchemy.dialects.postgresql import distinct_on, insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.dashboard_errors import already_taken, blocked, last_admin, not_found, out_of_date
from app.core.passwords import hash_password
from app.models import AuditRecord, DashboardUser
from app.services.audit import add_audit_record
from app.services.logins import add_login, end_all_logins

RECENT_CHANGES = 50


async def list_people(session_factory: async_sessionmaker[AsyncSession]) -> dict[str, list[dict]]:
    """Everyone, in the three lists of the People page. Only the columns it shows, never a password."""
    waiting = (
        select(DashboardUser.username, DashboardUser.email, DashboardUser.created_at.label("signed_up_at"))
        .where(DashboardUser.status == "waiting")
        .order_by(DashboardUser.created_at, DashboardUser.username)  # longest waiting first
    )
    approved_or_removed = (
        select(DashboardUser.username, DashboardUser.email, DashboardUser.role, DashboardUser.status)
        .where(DashboardUser.status.in_(("approved", "removed")))
        .order_by(func.lower(DashboardUser.username))
    )
    # Someone can be blocked, unblocked and blocked again: only the newest block counts.
    last_block = (
        select(AuditRecord.id, AuditRecord.person, AuditRecord.who, AuditRecord.when)
        .where(AuditRecord.what == "person rejected")
        .ext(distinct_on(AuditRecord.person))
        .order_by(AuditRecord.person, AuditRecord.id.desc())
        .subquery()
    )
    blocked_people = (
        select(
            DashboardUser.username,
            DashboardUser.email,
            last_block.c.who.label("blocked_by"),
            last_block.c.when.label("blocked_at"),
        )
        .join(last_block, last_block.c.person == DashboardUser.username)
        .where(DashboardUser.status == "rejected")
        .order_by(last_block.c.id.desc())  # newest block first
    )
    queries = {"waiting": waiting, "people": approved_or_removed, "blocked": blocked_people}
    async with session_factory() as session:
        return {name: [row._asdict() for row in await session.execute(query)] for name, query in queries.items()}


async def look_up(
    session_factory: async_sessionmaker[AsyncSession], username: str, with_changes: bool
) -> tuple[Row, list[AuditRecord] | None]:
    """One person, and the newest audit records about them. Without `with_changes` the audit isn't read."""
    async with session_factory() as session:
        query = select(
            DashboardUser.username, DashboardUser.email, DashboardUser.role, DashboardUser.status
        ).where(DashboardUser.username == username)
        person = (await session.execute(query)).one_or_none()
        if person is None:
            raise not_found()
        if not with_changes:
            return person, None
        changes = await session.scalars(
            select(AuditRecord)
            # Capitals don't count: unblocking used to delete the sign-up, so an old "Mia" may be today's "mia".
            .where(func.lower(AuditRecord.person) == func.lower(username))
            .order_by(AuditRecord.id.desc())
            .limit(RECENT_CHANGES)
        )
        return person, list(changes)


async def sign_up(
    session_factory: async_sessionmaker[AsyncSession], username: str, password: str, email: str, now: datetime
) -> tuple[DashboardUser, str]:
    """Add a person and log them in. Gives the person and their cookie's secret.

    The first one ever is an approved admin, everyone after waits as a viewer.
    """
    password_hash = await hash_password(password)  # slow, so before the lock
    async with session_factory() as session, session.begin():
        # One sign-up at a time, or two "first" people could both become admin. Reading isn't held up.
        await session.execute(text("LOCK TABLE dashboard_users IN SHARE ROW EXCLUSIVE MODE"))
        is_first = await session.scalar(select(DashboardUser.id).limit(1)) is None
        person = await session.scalar(
            insert(DashboardUser)
            .values(
                username=username,
                email=email,
                password_hash=password_hash,
                role="admin" if is_first else "viewer",
                status="approved" if is_first else "waiting",
                created_at=now,
            )
            # The unique indexes decide what's taken, so capitals don't count.
            .on_conflict_do_nothing()
            .returning(DashboardUser)
        )
        if person is None:
            raise blocked() if await _is_blocked(session, username, email) else already_taken()
        cookie_secret = add_login(session, person.id, now)
    return person, cookie_secret


async def _is_blocked(session: AsyncSession, username: str, email: str) -> bool:
    """Is the username or the email a rejected person's? Capitals don't count."""
    query = select(DashboardUser.id).where(
        DashboardUser.status == "rejected",
        or_(
            func.lower(DashboardUser.username) == func.lower(username),
            func.lower(DashboardUser.email) == func.lower(email),
        ),
    )
    # Two rows can match: one by the username, another by the email.
    return await session.scalar(query.limit(1)) is not None


async def _lock_person(session: AsyncSession, username: str) -> DashboardUser:
    """The person with exactly this username, locked until the caller's transaction ends.

    So of two admins changing one person at once, the second sees what the first did.
    """
    person = await session.scalar(
        select(DashboardUser).where(DashboardUser.username == username).with_for_update()
    )
    if person is None:
        raise not_found()
    return person


async def _lock_person_and_admins(session: AsyncSession, username: str) -> tuple[DashboardUser, bool]:
    """The person, and whether they're the only admin. Only approved admins count.

    The admins are locked too, so the answer stays true until the caller's transaction ends.
    """
    is_admin = and_(DashboardUser.role == "admin", DashboardUser.status == "approved")
    locked = await session.scalars(
        select(DashboardUser)
        .where(or_(DashboardUser.username == username, is_admin))
        # One query, always in the same order, or two admins who demote each other could wait for each other forever.
        .order_by(DashboardUser.username)
        .with_for_update()
    )
    found = {person.username: person for person in locked}
    if username not in found:
        raise not_found()
    person = found[username]
    # Everyone else that was found is an admin.
    return person, person.role == "admin" and len(found) == 1


def _check_approved(person: DashboardUser) -> None:
    if person.status != "approved":
        raise out_of_date(f"{person.username} isn't approved")


async def approve(
    session_factory: async_sessionmaker[AsyncSession], username: str, admin: str, now: datetime
) -> DashboardUser:
    """A waiting person gets in, as the viewer they signed up as."""
    async with session_factory() as session, session.begin():
        person = await _lock_person(session, username)
        if person.status != "waiting":
            raise out_of_date(f"{person.username} isn't waiting any more")
        person.status = "approved"
        add_audit_record(
            session, who=admin, what="person approved", when=now, person=person.username,
            old_value="waiting", new_value="approved",
        )
    return person


async def reject(
    session_factory: async_sessionmaker[AsyncSession], username: str, admin: str, now: datetime
) -> DashboardUser:
    """A waiting person is turned away: their username and email are blocked from signing up."""
    async with session_factory() as session, session.begin():
        person = await _lock_person(session, username)
        if person.status != "waiting":
            raise out_of_date(f"{person.username} isn't waiting any more")
        person.status = "rejected"
        add_audit_record(
            session, who=admin, what="person rejected", when=now, person=person.username,
            old_value="waiting", new_value="rejected",
        )
    return person


async def unblock(session_factory: async_sessionmaker[AsyncSession], username: str, admin: str, now: datetime) -> None:
    """A rejected person waits for approval again, with the account and password they had."""
    async with session_factory() as session, session.begin():
        person = await _lock_person(session, username)
        if person.status != "rejected":
            raise out_of_date(f"{person.username} isn't on the blocked list any more")
        person.status = "waiting"
        # Someone rejected while on the Waiting screen still has a login, and it would work again now.
        await end_all_logins(session, person.id)
        add_audit_record(
            session, who=admin, what="person unblocked", when=now, person=person.username,
            old_value="rejected", new_value="waiting",
        )


async def change_role(
    session_factory: async_sessionmaker[AsyncSession], username: str, role: str, admin: str, now: datetime
) -> DashboardUser:
    """An approved viewer becomes an admin, or an admin a viewer. It counts from their next click."""
    async with session_factory() as session, session.begin():
        person, is_only_admin = await _lock_person_and_admins(session, username)
        _check_approved(person)
        if person.role == role:
            raise out_of_date(f"{person.username} is already {'an admin' if role == 'admin' else 'a viewer'}")
        if is_only_admin:
            raise last_admin()
        add_audit_record(
            session, who=admin, what="role changed", when=now, person=person.username,
            old_value=person.role, new_value=role,
        )
        person.role = role
    return person


async def set_password(
    session_factory: async_sessionmaker[AsyncSession], username: str, password: str, admin: str, now: datetime
) -> None:
    """An approved person gets a new password. All their logins end, so whoever knew the old one is out."""
    password_hash = await hash_password(password)  # slow, so before the lock
    async with session_factory() as session, session.begin():
        person = await _lock_person(session, username)
        _check_approved(person)
        person.password_hash = password_hash
        await end_all_logins(session, person.id)
        # Only that it was changed: neither the password nor its hash goes in the audit.
        add_audit_record(session, who=admin, what="password changed", when=now, person=person.username)


async def remove(
    session_factory: async_sessionmaker[AsyncSession], username: str, admin: str, now: datetime
) -> DashboardUser:
    """An approved person loses access at once. Their username and email stay taken."""
    async with session_factory() as session, session.begin():
        person, is_only_admin = await _lock_person_and_admins(session, username)
        _check_approved(person)
        if is_only_admin:
            raise last_admin()
        person.status = "removed"
        person.role = "viewer"  # so no removed person shows as an admin, and whoever is brought back is a viewer
        await end_all_logins(session, person.id)
        add_audit_record(
            session, who=admin, what="person removed", when=now, person=person.username,
            old_value="approved", new_value="removed",
        )
    return person


async def bring_back(
    session_factory: async_sessionmaker[AsyncSession], username: str, admin: str, now: datetime
) -> DashboardUser:
    """A removed person gets in again, with their old password, as the viewer that removing made them."""
    async with session_factory() as session, session.begin():
        person = await _lock_person(session, username)
        if person.status != "removed":
            raise out_of_date(f"{person.username} isn't removed")
        person.status = "approved"
        add_audit_record(
            session, who=admin, what="person brought back", when=now, person=person.username,
            old_value="removed", new_value="approved",
        )
    return person
