"""The audit: who changed what, and when."""
from datetime import datetime

from sqlalchemy.ext.asyncio import AsyncSession

from app.models import AuditRecord

# Each action, by what a record stores as `what`: its kind and the sentence the dashboard shows.
ACTIONS = {
    "person approved": ("Person", "Approved {person} as Viewer"),
    "person rejected": ("Person", "Blocked {person}"),
    "person unblocked": ("Person", "Removed {person} from the blocked list"),
    "role changed": ("Person", "{person}'s role"),
    "password changed": ("Person", "Set a new password for {person}"),
    "person removed": ("Person", "Removed {person}"),
    "person brought back": ("Person", "Approved {person} again"),
}


def kind_of(record: AuditRecord) -> str:
    return ACTIONS[record.what][0]


def sentence_for(record: AuditRecord) -> str:
    return ACTIONS[record.what][1].format(person=record.person)


def describe_record(record: AuditRecord) -> dict:
    """A record as the dashboard reads it: `what` is the sentence, not what's stored."""
    return {
        "id": record.id,
        "when": record.when,
        "who": record.who,
        "what": sentence_for(record),
        "from": record.old_value,
        "to": record.new_value,
    }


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
