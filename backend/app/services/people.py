"""People: everyone with a dashboard account."""
from collections.abc import Sequence
from datetime import datetime

from sqlalchemy import ColumnElement, Row, Select, Text, and_, case, cast, func, or_, select, text, tuple_
from sqlalchemy.dialects.postgresql import distinct_on, insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from sqlalchemy.orm import aliased

from app.core.dashboard_errors import already_taken, blocked, last_admin, not_found, out_of_date
from app.core.passwords import hash_password
from app.core.search import contains, starts_with
from app.models import AuditRecord, DashboardUser
from app.services.audit import add_audit_record, audit_rows
from app.services.logins import add_login, end_all_logins

RECENT_CHANGES = 50
PAGE_SIZE = 50

# Each role and status as the pages write it, which is what a search is compared with.
ROLE_WORDS = {"admin": "Admin", "viewer": "Viewer"}
STATUS_WORDS = {"waiting": "Waiting", "approved": "Approved", "removed": "Removed", "rejected": "Blocked"}


def _matches(words: str) -> ColumnElement[bool]:
    """Any part of the username or email, or the start of the status or role."""
    return or_(
        contains(DashboardUser.username, words),
        contains(DashboardUser.email, words),
        starts_with(case(STATUS_WORDS, value=cast(DashboardUser.status, Text)), words),
        # No page shows a role for someone who is waiting or blocked, so their role isn't searched.
        and_(
            DashboardUser.status.in_(("approved", "removed")),
            starts_with(case(ROLE_WORDS, value=cast(DashboardUser.role, Text)), words),
        ),
    )


def _blocked_list(after: str | None) -> tuple[Select, ColumnElement[bool] | None]:
    """The blocked people, with who blocked each one and when, if the audit says. Like _people_list."""
    # Someone can be blocked, unblocked and blocked again: only the newest block counts.
    last_block = (
        select(AuditRecord.id, AuditRecord.done_to_id, AuditRecord.done_by_id, AuditRecord.created_at)
        .where(AuditRecord.action == "person_rejected")
        .ext(distinct_on(AuditRecord.done_to_id))
        .order_by(AuditRecord.done_to_id, AuditRecord.id.desc())
        .subquery()
    )
    blocked_by = aliased(DashboardUser)
    # Newest block first. Someone without a block in the audit (a dummy, task 130) comes after, by their own id.
    order = func.coalesce(last_block.c.id, -DashboardUser.id)
    query = (
        select(
            DashboardUser.username,
            DashboardUser.email,
            blocked_by.username.label("blocked_by"),
            last_block.c.created_at.label("blocked_at"),
        )
        .outerjoin(last_block, last_block.c.done_to_id == DashboardUser.id)
        .outerjoin(blocked_by, blocked_by.id == last_block.c.done_by_id)
        .where(DashboardUser.status == "rejected")
        .order_by(order.desc())
    )
    # Their block stays in the audit after they're unblocked.
    its_order = (
        select(func.coalesce(func.max(AuditRecord.id), -DashboardUser.id))
        .select_from(DashboardUser)
        .outerjoin(
            AuditRecord,
            and_(AuditRecord.done_to_id == DashboardUser.id, AuditRecord.action == "person_rejected"),
        )
        .where(DashboardUser.username == after)
        .group_by(DashboardUser.id)
    )
    return query, None if after is None else order < its_order.scalar_subquery()


def _people_list(name: str, after: str | None) -> tuple[Select, ColumnElement[bool] | None]:
    """One list of the People page, in its order, and what's true of the rows behind the person `after`.

    Only the columns the page shows, never a password. That person may have left the list meanwhile (approved, say),
    so their place is worked out from what they still have, and the list goes on from there.
    """
    if name == "waiting":
        order = (DashboardUser.created_at, DashboardUser.username)  # longest waiting first
        query = (
            select(DashboardUser.username, DashboardUser.email, DashboardUser.created_at.label("signed_up_at"))
            .where(DashboardUser.status == "waiting")
            .order_by(*order)
        )
        signed_up_at = select(DashboardUser.created_at).where(DashboardUser.username == after).scalar_subquery()
        return query, None if after is None else tuple_(*order) > tuple_(signed_up_at, after)
    if name == "people":
        order = func.lower(DashboardUser.username)  # no two have the same
        query = (
            select(DashboardUser.username, DashboardUser.email, DashboardUser.role, DashboardUser.status)
            .where(DashboardUser.status.in_(("approved", "removed")))
            .order_by(order)
        )
        return query, None if after is None else order > func.lower(after)
    return _blocked_list(after)


async def _page(session: AsyncSession, name: str, search: str, after: str | None = None) -> dict:
    """50 rows of one list, how many there are in all for this search, and whether there are more behind these."""
    query, behind = _people_list(name, after)
    if search:
        query = query.where(_matches(search))
    total = await session.scalar(select(func.count()).select_from(query.subquery()))
    if behind is not None:
        query = query.where(behind)
    rows = (await session.execute(query.limit(PAGE_SIZE + 1))).all()  # one more, to tell whether there's more
    return {"people": [row._asdict() for row in rows[:PAGE_SIZE]], "total": total, "more": len(rows) > PAGE_SIZE}


async def list_people(session_factory: async_sessionmaker[AsyncSession], search: str) -> dict[str, dict]:
    """The first page of each of the three lists."""
    async with session_factory() as session:
        return {name: await _page(session, name, search) for name in ("waiting", "people", "blocked")}


async def more_people(
    session_factory: async_sessionmaker[AsyncSession], name: str, after: str, search: str
) -> dict:
    """The next page of one list, behind the person `after`."""
    async with session_factory() as session:
        return await _page(session, name, search, after)


async def count_waiting(session_factory: async_sessionmaker[AsyncSession]) -> int:
    async with session_factory() as session:
        return await session.scalar(select(func.count()).where(DashboardUser.status == "waiting"))


async def look_up(session_factory: async_sessionmaker[AsyncSession], username: str) -> tuple[Row, Sequence[Row]]:
    """One person, and the newest audit records about them."""
    async with session_factory() as session:
        query = select(
            DashboardUser.id, DashboardUser.username, DashboardUser.email, DashboardUser.role, DashboardUser.status
        ).where(DashboardUser.username == username)
        person = (await session.execute(query)).one_or_none()
        if person is None:
            raise not_found()
        changes = await session.execute(
            audit_rows()
            .where(AuditRecord.done_to_id == person.id)
            .order_by(AuditRecord.id.desc())
            .limit(RECENT_CHANGES)
        )
        return person, changes.all()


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
    With "key_share", audit records can still be saved that point at the person meanwhile. Without it, two admins
    who set each other's password would wait for each other forever.
    """
    person = await session.scalar(
        select(DashboardUser).where(DashboardUser.username == username).with_for_update(key_share=True)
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
        .with_for_update(key_share=True)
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
    session_factory: async_sessionmaker[AsyncSession], username: str, admin_id: int, now: datetime
) -> DashboardUser:
    """A waiting person gets in, as the viewer they signed up as."""
    async with session_factory() as session, session.begin():
        person = await _lock_person(session, username)
        if person.status != "waiting":
            raise out_of_date(f"{person.username} isn't waiting any more")
        person.status = "approved"
        add_audit_record(
            session, done_by_id=admin_id, action="person_approved", when=now, done_to_id=person.id,
            old_value="waiting", new_value="approved",
        )
    return person


async def reject(
    session_factory: async_sessionmaker[AsyncSession], username: str, admin_id: int, now: datetime
) -> DashboardUser:
    """A waiting person is turned away: their username and email are blocked from signing up."""
    async with session_factory() as session, session.begin():
        person = await _lock_person(session, username)
        if person.status != "waiting":
            raise out_of_date(f"{person.username} isn't waiting any more")
        person.status = "rejected"
        add_audit_record(
            session, done_by_id=admin_id, action="person_rejected", when=now, done_to_id=person.id,
            old_value="waiting", new_value="rejected",
        )
    return person


async def unblock(
    session_factory: async_sessionmaker[AsyncSession], username: str, admin_id: int, now: datetime
) -> None:
    """A rejected person waits for approval again, with the account and password they had."""
    async with session_factory() as session, session.begin():
        person = await _lock_person(session, username)
        if person.status != "rejected":
            raise out_of_date(f"{person.username} isn't on the blocked list any more")
        person.status = "waiting"
        # Someone rejected while on the Waiting screen still has a login, and it would work again now.
        await end_all_logins(session, person.id)
        add_audit_record(
            session, done_by_id=admin_id, action="person_unblocked", when=now, done_to_id=person.id,
            old_value="rejected", new_value="waiting",
        )


async def change_role(
    session_factory: async_sessionmaker[AsyncSession], username: str, role: str, admin_id: int, now: datetime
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
            session, done_by_id=admin_id, action="role_changed", when=now, done_to_id=person.id,
            old_value=person.role, new_value=role,
        )
        person.role = role
    return person


async def set_password(
    session_factory: async_sessionmaker[AsyncSession], username: str, password: str, admin_id: int, now: datetime
) -> None:
    """An approved person gets a new password. All their logins end, so whoever knew the old one is out."""
    password_hash = await hash_password(password)  # slow, so before the lock
    async with session_factory() as session, session.begin():
        person = await _lock_person(session, username)
        _check_approved(person)
        person.password_hash = password_hash
        await end_all_logins(session, person.id)
        # Only that it was changed: neither the password nor its hash goes in the audit.
        add_audit_record(session, done_by_id=admin_id, action="password_changed", when=now, done_to_id=person.id)


async def remove(
    session_factory: async_sessionmaker[AsyncSession], username: str, admin_id: int, now: datetime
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
            session, done_by_id=admin_id, action="person_removed", when=now, done_to_id=person.id,
            old_value="approved", new_value="removed",
        )
    return person


async def bring_back(
    session_factory: async_sessionmaker[AsyncSession], username: str, admin_id: int, now: datetime
) -> DashboardUser:
    """A removed person gets in again, with their old password, as the viewer that removing made them."""
    async with session_factory() as session, session.begin():
        person = await _lock_person(session, username)
        if person.status != "removed":
            raise out_of_date(f"{person.username} isn't removed")
        person.status = "approved"
        add_audit_record(
            session, done_by_id=admin_id, action="person_brought_back", when=now, done_to_id=person.id,
            old_value="removed", new_value="approved",
        )
    return person
