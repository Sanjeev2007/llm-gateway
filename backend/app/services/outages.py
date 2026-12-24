"""The outage switch: while an admin has marked a real company as down, its requests go to the other one."""
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.clock import Clock
from app.core.dashboard_errors import bad_request, not_found, out_of_date
from app.core.errors import COMPANY_LABELS, both_companies_down, company_label
from app.core.settings import FAKE_COMPANY, ModelConfig, Settings
from app.models import AuditRecord, Company
from app.services.audit import add_audit_record

# The first shows that a company is down, the second confirms it. More would only fill the audit.
RECORDS_PER_OUTAGE = 2


async def companies_down(session: AsyncSession) -> dict[str, bool]:
    """Every company in the database, and whether it's marked down."""
    return dict((await session.execute(select(Company.name, Company.is_down))).all())


async def _lock_company(session: AsyncSession, name: str) -> Company | None:
    """Lock the company's row, so that its switch and its "found down" records go one at a time.

    With "key_share", requests can still save rows that point at the company meanwhile.
    """
    return await session.get(Company, name, with_for_update={"key_share": True})


async def _outage_is_recorded(session: AsyncSession, name: str) -> bool:
    """Whether the outage going on already has all its "found down" records."""
    marked_down = select(func.max(AuditRecord.id)).where(
        AuditRecord.what == "company marked down", AuditRecord.company == name
    )
    found_down = select(func.count()).where(
        AuditRecord.what == "company found down",
        AuditRecord.company == name,
        AuditRecord.id > marked_down.scalar_subquery(),
    )
    return await session.scalar(found_down) >= RECORDS_PER_OUTAGE


async def _record_found_down(session_factory: async_sessionmaker[AsyncSession], name: str, clock: Clock) -> None:
    """Save that a request found this company down, for the first requests of an outage."""
    async with session_factory() as session, session.begin():
        # Looked at before locking too, so that the rest of the outage's requests don't wait in line.
        if await _outage_is_recorded(session, name):
            return
        company = await _lock_company(session, name)
        # Meanwhile an admin may have marked it up, or other requests may have saved the last record.
        if company.is_down and not await _outage_is_recorded(session, name):
            add_audit_record(session, who=None, what="company found down", company=name, when=clock.now())


async def choose_model(
    session_factory: async_sessionmaker[AsyncSession], asked: ModelConfig, settings: Settings, clock: Clock
) -> ModelConfig:
    """The model that will answer: the one the app asked for, or its backup while that company is marked down."""
    async with session_factory() as session:
        down = await companies_down(session)
    if not down.get(asked.company):
        return asked

    await _record_found_down(session_factory, asked.company, clock)
    backup = settings.models[asked.backup_model]
    if down.get(backup.company):
        await _record_found_down(session_factory, backup.company, clock)
        raise both_companies_down()
    return backup


async def set_company_down(
    session_factory: async_sessionmaker[AsyncSession], name: str, down: bool, who: str, clock: Clock
) -> None:
    """Mark a company down or up, with its audit record."""
    if name == FAKE_COMPANY:
        raise bad_request("Northwind AI can't be marked down: it has its own modes")
    new, old = ("down", "up") if down else ("up", "down")
    async with session_factory() as session, session.begin():
        # Locked, so that of two admins pressing at once, the second sees what the first did.
        # A made-up name isn't looked up: it can hold characters the database refuses.
        company = await _lock_company(session, name) if name in COMPANY_LABELS else None
        if company is None:
            raise not_found("There is no such company")
        if company.is_down == down:
            raise out_of_date(f"{company_label(name)} is already {new}")
        company.is_down = down
        add_audit_record(
            session,
            who=who,
            what=f"company marked {new}",
            company=name,
            old_value=old,
            new_value=new,
            when=clock.now(),  # not before the lock, or a later record could have an earlier time
        )
