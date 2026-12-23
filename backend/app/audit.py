"""The audit: who changed what, and when."""
from datetime import datetime

from sqlalchemy.ext.asyncio import AsyncSession

from app.models import AuditRecord


def add_audit_record(
    session: AsyncSession,
    *,
    who: str,
    what: str,
    when: datetime,
    person: str,
    old_value: str | None = None,
    new_value: str | None = None,
) -> None:
    """Add a record to the caller's transaction, so the change and its record save together or not at all."""
    session.add(
        AuditRecord(who=who, what=what, when=when, person=person, old_value=old_value, new_value=new_value)
    )
