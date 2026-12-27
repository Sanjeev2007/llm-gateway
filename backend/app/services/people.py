"""People: everyone with a dashboard account."""
from collections.abc import Sequence
from datetime import datetime
from functools import partial

from sqlalchemy import ColumnElement, Row, Select, Text, and_, case, cast, func, or_, select, text, tuple_
from sqlalchemy.dialects.postgresql import distinct_on, insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from sqlalchemy.orm import aliased

from app.core.dashboard_errors import already_taken, blocked, last_admin, not_found, out_of_date
from app.core.paging import ROWS_TO_READ, first_page
from app.core.passwords import hash_password
from app.core.search import contains, field_conditions, starts_with
from app.models import IS_APPROVED_ADMIN, AuditRecord, DashboardUser
from app.services.audit import add_audit_record, audit_rows
from app.services.emails import Emails
from app.services.logins import add_login, end_all_logins

RECENT_CHANGES = 50

# Each role and status as the pages write it, which is what a search is compared with.
ROLE_WORDS = {"admin": "Admin", "viewer": "Viewer"}
STATUS_WORDS = {"waiting": "Waiting", "approved": "Approved", "removed": "Removed", "rejected": "Blocked"}

# Who is in each list of the People page. Its tiles count by the same.
IN_LIST = {
    "waiting": DashboardUser.status == "waiting",
    "people": DashboardUser.status.in_(("approved", "removed")),
    "blocked": DashboardUser.status == "rejected",
}


def _has_role(word: str) -> ColumnElement[bool]:
    # No page shows a role for someone who is waiting or blocked, so their role isn't searched.
    return and_(
        DashboardUser.status.in_(("approved", "removed")),
        starts_with(case(ROLE_WORDS, value=cast(DashboardUser.role, Text)), word),
    )


# What the search box takes as name:, email:, role: and status:.
SEARCH_FIELDS = {
    "name": partial(contains, DashboardUser.username),
    "email": partial(contains, DashboardUser.email),
    "role": _has_role,
    "status": partial(starts_with, case(STATUS_WORDS, value=cast(DashboardUser.status, Text))),
}


def _anywhere(words: str) -> ColumnElement[bool]:
    """Any part of the username or email, or the start of the status or role."""
    return or_(*(fits(words) for fits in SEARCH_FIELDS.values()))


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
        .where(IN_LIST["blocked"])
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
            .where(IN_LIST[name])
            .order_by(*order)
        )
        signed_up_at = select(DashboardUser.created_at).where(DashboardUser.username == after).scalar_subquery()
        return query, None if after is None else tuple_(*order) > tuple_(signed_up_at, after)
    if name == "people":
        order = func.lower(DashboardUser.username)  # no two have the same
        query = (
            select(DashboardUser.username, DashboardUser.email, DashboardUser.role, DashboardUser.status)
            .where(IN_LIST[name])
            .order_by(order)
        )
        return query, None if after is None else order > func.lower(after)
    return _blocked_list(after)


async def _page(session: AsyncSession, name: str, search: str, after: str | None = None) -> dict:
    """50 rows of one list, how many there are in all for this search, and whether there are more behind these."""
    query, behind = _people_list(name, after)
    query = query.where(*field_conditions(search, SEARCH_FIELDS, _anywhere))
    total = await session.scalar(select(func.count()).select_from(query.subquery()))
    if behind is not None:
        query = query.where(behind)
    rows, more = first_page((await session.execute(query.limit(ROWS_TO_READ))).all())
    return {"people": [row._asdict() for row in rows], "total": total, "more": more}


async def list_people(session_factory: async_sessionmaker[AsyncSession], search: str) -> dict[str, dict]:
    """The first page of each of the three lists, and how many are in each when nothing is searched."""
    everyone = select(*(func.count().filter(in_it).label(name) for name, in_it in IN_LIST.items()))
    async with session_factory() as session:
        lists = {name: await _page(session, name, search) for name in IN_LIST}
        return lists | {"everyone": (await session.execute(everyone)).one()._asdict()}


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


def tell_admins_who_waits(
    emails: Emails, session_factory: async_sessionmaker[AsyncSession], person: DashboardUser, dashboard_url: str
) -> None:
    """Email every admin about a new sign-up. In the background: the sign-up is saved and waits for no email."""
    emails.in_background(
        emails.send_to_admins(
            session_factory,
            f"{person.username} is waiting for approval",
            f"{person.username} ({person.email}) signed up and is waiting for approval.\n\n"
            f"Approve or block them on the People page: {dashboard_url}/people\n",
        )
    )


def _has_one_of(username: str | None, email: str | None) -> ColumnElement[bool]:
    """Is this the person's username or email? Capitals don't count, as in the unique indexes. None matches nobody."""
    return or_(
        func.lower(DashboardUser.username) == func.lower(username),
        func.lower(DashboardUser.email) == func.lower(email),
    )


async def _is_blocked(session: AsyncSession, username: str | None, email: str | None) -> bool:
    """Is the username or the email a rejected person's?"""
    query = select(DashboardUser.id).where(DashboardUser.status == "rejected", _has_one_of(username, email))
    # Two rows can match: one by the username, another by the email.
    return await session.scalar(query.limit(1)) is not None


async def sign_up_problem(session: AsyncSession, username: str | None, email: str | None) -> str | None:
    """What signing up would say about this username or email, or nothing.

    It only reads and locks nothing, and tells nothing about whose it is: signing up still decides.
    """
    if await _is_blocked(session, username, email):
        return blocked().message
    taken = select(DashboardUser.id).where(_has_one_of(username, email)).limit(1)
    return None if await session.scalar(taken) is None else already_taken().message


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
    locked = await session.scalars(
        select(DashboardUser)
        .where(or_(DashboardUser.username == username, IS_APPROVED_ADMIN))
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


def _check_waiting(person: DashboardUser) -> None:
    if person.status != "waiting":
        raise out_of_date(f"{person.username} isn't waiting any more")


def _set_status(
    session: AsyncSession, person: DashboardUser, status: str, action: str, admin_id: int, now: datetime
) -> None:
    """Give a locked person another status, with the audit record of it."""
    add_audit_record(
        session, done_by_id=admin_id, action=action, when=now, done_to_id=person.id,
        old_value=person.status, new_value=status,
    )
    person.status = status


async def approve(
    session_factory: async_sessionmaker[AsyncSession], username: str, admin_id: int, now: datetime
) -> DashboardUser:
    """A waiting person gets in, as the viewer they signed up as."""
    async with session_factory() as session, session.begin():
        person = await _lock_person(session, username)
        _check_waiting(person)
        _set_status(session, person, "approved", "person_approved", admin_id, now)
    return person


async def reject(
    session_factory: async_sessionmaker[AsyncSession], username: str, admin_id: int, now: datetime
) -> DashboardUser:
    """A waiting person is turned away: their username and email are blocked from signing up."""
    async with session_factory() as session, session.begin():
        person = await _lock_person(session, username)
        _check_waiting(person)
        _set_status(session, person, "rejected", "person_rejected", admin_id, now)
    return person


async def unblock(
    session_factory: async_sessionmaker[AsyncSession], username: str, admin_id: int, now: datetime
) -> None:
    """A rejected person waits for approval again, with the account and password they had."""
    async with session_factory() as session, session.begin():
        person = await _lock_person(session, username)
        if person.status != "rejected":
            raise out_of_date(f"{person.username} isn't on the blocked list any more")
        _set_status(session, person, "waiting", "person_unblocked", admin_id, now)
        # Someone rejected while on the Waiting screen still has a login, and it would work again now.
        await end_all_logins(session, person.id)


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


async def change_password(
    session: AsyncSession, person: DashboardUser, password_hash: str, action: str, done_by_id: int, now: datetime
) -> None:
    """Give a locked person another password, with the audit record of it."""
    person.password_hash = password_hash
    await end_all_logins(session, person.id)
    # Only that it was changed: neither the password nor its hash goes in the audit.
    add_audit_record(session, done_by_id=done_by_id, action=action, when=now, done_to_id=person.id)


async def set_password(
    session_factory: async_sessionmaker[AsyncSession], username: str, password: str, admin_id: int, now: datetime
) -> None:
    """An approved person gets a new password. All their logins end, so whoever knew the old one is out."""
    password_hash = await hash_password(password)  # slow, so before the lock
    async with session_factory() as session, session.begin():
        person = await _lock_person(session, username)
        _check_approved(person)
        await change_password(session, person, password_hash, "password_changed", admin_id, now)


async def remove(
    session_factory: async_sessionmaker[AsyncSession], username: str, admin_id: int, now: datetime
) -> DashboardUser:
    """An approved person loses access at once. Their username and email stay taken."""
    async with session_factory() as session, session.begin():
        person, is_only_admin = await _lock_person_and_admins(session, username)
        _check_approved(person)
        if is_only_admin:
            raise last_admin()
        person.role = "viewer"  # so no removed person shows as an admin, and whoever is brought back is a viewer
        _set_status(session, person, "removed", "person_removed", admin_id, now)
        await end_all_logins(session, person.id)
    return person


async def bring_back(
    session_factory: async_sessionmaker[AsyncSession], username: str, admin_id: int, now: datetime
) -> DashboardUser:
    """A removed person gets in again, with their old password, as the viewer that removing made them."""
    async with session_factory() as session, session.begin():
        person = await _lock_person(session, username)
        if person.status != "removed":
            raise out_of_date(f"{person.username} isn't removed")
        _set_status(session, person, "approved", "person_brought_back", admin_id, now)
    return person
