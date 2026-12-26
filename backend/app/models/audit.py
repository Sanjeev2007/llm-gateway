"""The audit of changes."""
from sqlalchemy import Enum, ForeignKey, Index, Integer, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, HasDates

# Every action there is: its kind, and the sentence the dashboard shows. services/audit.py fills in the {}.
# A new action also needs a migration that adds it to the enum.
ACTIONS = {
    "person_approved": ("Person", "Approved {person} as Viewer"),
    "person_rejected": ("Person", "Blocked {person}"),
    "person_unblocked": ("Person", "Removed {person} from the blocked list"),
    "role_changed": ("Person", "{person}'s role"),
    "password_changed": ("Person", "Set a new password for {person}"),
    "password_reset": ("Person", "{person} set a new password by email"),
    "person_removed": ("Person", "Removed {person}"),
    "person_brought_back": ("Person", "Approved {person} again"),
    "app_added": ("App", "Added {app}"),
    "app_renamed": ("App", "Renamed {app}"),
    "app_deleted": ("App", "Deleted {app}"),
    # Its two values say which limit it is, as in "60 requests a minute".
    "limit_changed": ("App", "{app}'s limit"),
    "default_model_changed": ("App", "{app}'s default model"),
    "key_created": ("Key", "Key created for {app}"),
    "key_cancelled": ("Key", "{app}'s key cancelled"),
    "key_looked_at": ("Key looked at", "{app}'s key looked at (made {made})"),
    "developer_added": ("Developer", "Added {developer} ({email}) to {app}"),
    "developer_removed": ("Developer", "Removed {developer} ({email}) from {app}"),
    "developer_name_changed": ("Developer", "{developer}'s name"),
    "developer_email_changed": ("Developer", "{developer}'s email"),
    "monthly_amount_changed": ("Budget", "{app}: {provider} monthly amount"),
    "alert_level_changed": ("Budget", "{app}: {provider} alert level"),
    "provider_marked_down": ("Outage switch", "{provider} marked down"),
    "provider_marked_up": ("Outage switch", "{provider} marked up"),
    "provider_found_down": ("Outage switch", "{provider} found down"),
    "fake_mode_changed": ("Fake provider", "Northwind AI mode"),
}


class AuditRecord(HasDates, Base):
    """Who changed what, and when (`created_at`). The database refuses to change or delete a record (migration 0018).

    It only points at people, developers, apps, providers and keys, which are never deleted. So it shows their names
    as they are now. What a change was from and to is in the two values.
    """

    __tablename__ = "audit_records"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    # Empty when a request found a provider down: no person did that.
    done_by_id: Mapped[int | None] = mapped_column(ForeignKey("dashboard_users.id"))
    # The person it was done to.
    done_to_id: Mapped[int | None] = mapped_column(ForeignKey("dashboard_users.id"))
    developer_id: Mapped[int | None] = mapped_column(ForeignKey("developers.id"))
    app_id: Mapped[int | None] = mapped_column(ForeignKey("apps.id"))
    ai_provider_id: Mapped[int | None] = mapped_column(ForeignKey("ai_providers.id"))
    gateway_key_id: Mapped[int | None] = mapped_column(ForeignKey("gateway_keys.id"))
    action: Mapped[str] = mapped_column(Enum(*ACTIONS, name="audit_record_action"), nullable=False)
    old_value: Mapped[str | None] = mapped_column(Text)
    new_value: Mapped[str | None] = mapped_column(Text)

    __table_args__ = (
        Index("audit_records_created_at", "created_at"),
        Index("audit_records_done_to", "done_to_id"),
        Index("audit_records_app", "app_id"),
        Index("audit_records_action", "action"),
    )
