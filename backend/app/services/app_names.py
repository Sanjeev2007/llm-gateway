"""App names: which are allowed, and which are taken. Save and the check while typing both ask here.

Only the database works out a name's simple form (letters and numbers, no capitals). Python has another idea
of what a letter or number is, for characters like "²".
"""
from sqlalchemy import Select, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dashboard_errors import DashboardError, already_taken, bad_request
from app.core.request_ids import INVALID_APP
from app.models import App, AuditRecord, simple_name_sql


def name_taken() -> DashboardError:
    return already_taken("app name already taken")


async def check_name_allowed(session: AsyncSession, name: str) -> None:
    """Refuse a name that no app can have."""
    simple = await session.scalar(text(f"SELECT {simple_name_sql('CAST(:name AS text)')}"), {"name": name})
    if not simple:
        raise bad_request("an app name needs at least one letter or number")
    # Request IDs of made-up keys start with this word, so no app can have it.
    if simple == INVALID_APP:
        raise name_taken()


def _renames_away_from(name: str, app_id: int) -> Select:
    """A rename by another app than this one away from `name`, which is SQL for a name. Old names are only in the audit."""
    same_name = text(f"{simple_name_sql('audit_records.old_value')} = {simple_name_sql(name)}")
    return (
        select(AuditRecord.id)
        .where(AuditRecord.action == "app_renamed", AuditRecord.app_id != app_id, same_name)
        .limit(1)
    )


async def check_old_names(session: AsyncSession, app_id: int) -> None:
    """Refuse this app's name if another app had it before a rename.

    Call it after the name is saved, in the same transaction. Saving waits for anyone who is just renaming
    away from the name, so their audit record is there to be found.
    """
    had_it_before = _renames_away_from("apps.name", app_id).join(App, App.id == app_id)
    if await session.scalar(had_it_before) is not None:
        raise name_taken()


async def name_problem(session: AsyncSession, name: str, app_id: int | None) -> str | None:
    """What Save would say about this name for a new app (None) or a renamed one, or nothing.

    It only reads and locks nothing, so the name can be gone a moment later: Save still decides.
    """
    try:
        await check_name_allowed(session, name)
    except DashboardError as refusal:
        return refusal.message
    other_than = app_id or 0  # no app has the id 0
    typed = "CAST(:name AS text)"
    same_name = text(f"{simple_name_sql('apps.name')} = {simple_name_sql(typed)}")
    # Save leaves this one to the unique index, which counts deleted apps too.
    has_it_now = select(App.id).where(App.id != other_than, same_name).limit(1)
    for query in (has_it_now, _renames_away_from(typed, other_than)):
        if await session.scalar(query.params(name=name)) is not None:
            return name_taken().message
    return None
