"""App names: which are allowed, and which are taken.

Only the database works out a name's simple form (letters and numbers, no capitals). Python has another idea
of what a letter or number is, for characters like "²".
"""
from sqlalchemy import select, text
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


async def check_old_names(session: AsyncSession, app_id: int) -> None:
    """Refuse this app's name if another app had it before a rename. Old names are only in the audit.

    Call it after the name is saved, in the same transaction. Saving waits for anyone who is just renaming
    away from the name, so their audit record is there to be found.
    """
    same_name = text(f"{simple_name_sql('audit_records.old_value')} = {simple_name_sql('apps.name')}")
    had_it_before = (
        select(AuditRecord.id)
        .join(App, App.id == app_id)
        .where(AuditRecord.action == "app_renamed", AuditRecord.app_id != app_id, same_name)
        .limit(1)
    )
    if await session.scalar(had_it_before) is not None:
        raise name_taken()
