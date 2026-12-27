"""The outage switch: while an admin has marked a real provider as down, its requests go to the other one."""
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.clock import Clock
from app.core.dashboard_errors import bad_request, not_found, out_of_date
from app.core.errors import PROVIDER_LABELS, both_providers_down, provider_label
from app.core.settings import FAKE_PROVIDER, ModelConfig, Settings
from app.models import AiProvider, AuditRecord, provider_id
from app.services.audit import add_audit_record

# The first shows that a provider is down, the second confirms it. More would only fill the audit.
RECORDS_PER_OUTAGE = 2


async def providers_down(session: AsyncSession) -> dict[str, bool]:
    """Every provider in the database, and whether it's marked down."""
    return dict((await session.execute(select(AiProvider.name, AiProvider.is_down))).all())


async def _lock_provider(session: AsyncSession, name: str) -> AiProvider | None:
    """Lock the provider's row, so that its switch and its "found down" records go one at a time.

    With "key_share", requests can still save rows that point at the provider meanwhile.
    """
    return await session.scalar(
        select(AiProvider).where(AiProvider.name == name).with_for_update(key_share=True)
    )


async def _outage_is_recorded(session: AsyncSession, name: str) -> bool:
    """Whether the outage going on already has all its "found down" records."""
    marked_down = select(func.max(AuditRecord.id)).where(
        AuditRecord.action == "provider_marked_down", AuditRecord.ai_provider_id == provider_id(name)
    )
    found_down = select(func.count()).where(
        AuditRecord.action == "provider_found_down",
        AuditRecord.ai_provider_id == provider_id(name),
        AuditRecord.id > marked_down.scalar_subquery(),
    )
    return await session.scalar(found_down) >= RECORDS_PER_OUTAGE


async def _record_found_down(session_factory: async_sessionmaker[AsyncSession], name: str, clock: Clock) -> None:
    """Save that a request found this provider down, for the first requests of an outage."""
    async with session_factory() as session, session.begin():
        # Looked at before locking too, so that the rest of the outage's requests don't wait in line.
        if await _outage_is_recorded(session, name):
            return
        row = await _lock_provider(session, name)
        # Meanwhile an admin may have marked it up, or other requests may have saved the last record.
        if row.is_down and not await _outage_is_recorded(session, name):
            add_audit_record(
                session, done_by_id=None, action="provider_found_down", ai_provider_id=row.id, when=clock.now()
            )


async def is_up(
    session_factory: async_sessionmaker[AsyncSession], provider: str, clock: Clock, in_audit: bool = True
) -> bool:
    """Whether a request may go to this provider now. That it's marked down goes in the audit."""
    async with session_factory() as session:
        down = await providers_down(session)
    if not down.get(provider):
        return True
    if in_audit:
        await _record_found_down(session_factory, provider, clock)
    return False


async def choose_model(
    session_factory: async_sessionmaker[AsyncSession], asked: ModelConfig, settings: Settings, clock: Clock
) -> ModelConfig:
    """The model that's tried first: the one the app asked for, or its backup while that provider is marked down."""
    if await is_up(session_factory, asked.provider, clock):
        return asked
    backup = settings.models[asked.backup_model]
    if await is_up(session_factory, backup.provider, clock):
        return backup
    raise both_providers_down()


async def set_provider_down(
    session_factory: async_sessionmaker[AsyncSession], name: str, down: bool, admin_id: int, clock: Clock
) -> None:
    """Mark a provider down or up, with its audit record."""
    if name == FAKE_PROVIDER:
        raise bad_request("Northwind AI can't be marked down: it has its own modes")
    new, old = ("down", "up") if down else ("up", "down")
    async with session_factory() as session, session.begin():
        # Locked, so that of two admins pressing at once, the second sees what the first did.
        # A made-up name isn't looked up: it can hold characters the database refuses.
        row = await _lock_provider(session, name) if name in PROVIDER_LABELS else None
        if row is None:
            raise not_found("There is no such provider")
        if row.is_down == down:
            raise out_of_date(f"{provider_label(name)} is already {new}")
        row.is_down = down
        add_audit_record(
            session,
            done_by_id=admin_id,
            action=f"provider_marked_{new}",
            ai_provider_id=row.id,
            old_value=old,
            new_value=new,
            when=clock.now(),  # not before the lock, or a later record could have an earlier time
        )
