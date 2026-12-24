"""The audit of changes."""
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Index, Integer, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class AuditRecord(Base):
    """Who changed what, and when. The database refuses to change or delete a record (migration 0011)."""

    __tablename__ = "audit_records"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    # Empty when a request found a provider down: no person did that.
    who: Mapped[str | None] = mapped_column(Text)
    what: Mapped[str] = mapped_column(Text, nullable=False)
    app_id: Mapped[int | None] = mapped_column(ForeignKey("apps.id"))
    company: Mapped[str | None] = mapped_column(ForeignKey("ai_providers.name"))
    key_id: Mapped[int | None] = mapped_column(ForeignKey("gateway_keys.id"))
    # The username it was done to. Plain text, as is `who`: a person's sign-up can be deleted, and the record must stay.
    person: Mapped[str | None] = mapped_column(Text)
    # As they were then. Never updated, even if the developer's name or email changes later.
    developer_name: Mapped[str | None] = mapped_column(Text)
    developer_email: Mapped[str | None] = mapped_column(Text)
    # The columns are called "from" and "to", but Python doesn't allow `from` as a name.
    old_value: Mapped[str | None] = mapped_column("from", Text)
    new_value: Mapped[str | None] = mapped_column("to", Text)
    when: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    __table_args__ = (
        Index("audit_records_when", "when"),
        Index("audit_records_app", "app_id"),
        Index("audit_records_what", "what"),
    )
