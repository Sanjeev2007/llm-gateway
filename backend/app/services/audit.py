"""The audit: who changed what, and when."""
from datetime import datetime

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import provider_label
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
    "app added": ("App", "Added {app}"),
    "app renamed": ("App", "Renamed {app}"),
    "app deleted": ("App", "Deleted {app}"),
    "key created": ("Key", "Key created for {app}"),
    "key cancelled": ("Key", "{app}'s key cancelled"),
    "key looked at": ("Key looked at", "{app}'s key looked at{made}"),
    "developer added": ("Developer", "Added {developer} ({email}) to {app}"),
    "developer removed": ("Developer", "Removed {developer} ({email}) from {app}"),
    "developer name changed": ("Developer", "{developer}'s name"),
    "developer email changed": ("Developer", "{developer}'s email"),
    "monthly amount changed": ("Budget", "{app}: {provider} monthly amount"),
    "alert level changed": ("Budget", "{app}: {provider} alert level"),
    "company marked down": ("Outage switch", "{provider} marked down"),
    "company marked up": ("Outage switch", "{provider} marked up"),
    "company found down": ("Outage switch", "{provider} found down"),
    "fake mode changed": ("Fake provider", "Northwind AI mode"),
}


def kind_of(record: AuditRecord) -> str:
    return ACTIONS[record.what][0]


def describe_record(record: AuditRecord, app_name: str | None = None, key_made_at: datetime | None = None) -> dict:
    """A record as the dashboard reads it: `what` is the sentence, not what's stored.

    A record about an app needs the app's name as it is now. `key_made_at` is when its key was made, if known.
    """
    made = ""
    if key_made_at:
        local = key_made_at.astimezone()  # the gateway's own time zone, like the audit's date filter
        made = f" (made {local.day} {local:%b %Y, %H:%M})"
    return {
        "id": record.id,
        "when": record.when,
        "who": record.who,
        # Names go in as values of format(), so a "{" in one is only text.
        "what": ACTIONS[record.what][1].format(
            person=record.person,
            app=app_name,
            provider=provider_label(record.company),
            developer=record.developer_name,
            email=record.developer_email,
            made=made,
        ),
        "from": record.old_value,
        "to": record.new_value,
    }


def add_audit_record(
    session: AsyncSession,
    *,
    who: str | None,
    what: str,
    when: datetime,
    person: str | None = None,
    app_id: int | None = None,
    company: str | None = None,
    key_id: int | None = None,
    developer_name: str | None = None,
    developer_email: str | None = None,
    old_value: str | None = None,
    new_value: str | None = None,
) -> None:
    """Add a record to the caller's transaction, so the change and its record save together or not at all.

    `who` is empty when no person did it.
    """
    session.add(
        AuditRecord(
            who=who,
            what=what,
            when=when,
            person=person,
            app_id=app_id,
            company=company,
            key_id=key_id,
            developer_name=developer_name,
            developer_email=developer_email,
            old_value=old_value,
            new_value=new_value,
        )
    )
