"""Dashboard accounts and their logins."""
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, Text, text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class Person(Base):
    """Everyone with a dashboard account. A removed person is kept, so the audit still shows their name."""

    __tablename__ = "people"

    # Can't be changed once signed up, so it can be the primary key.
    username: Mapped[str] = mapped_column(Text, primary_key=True)
    email: Mapped[str] = mapped_column(Text, nullable=False)
    # The hash, never the password.
    password: Mapped[str] = mapped_column(Text, nullable=False)
    role: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(Text, nullable=False)
    signed_up_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    __table_args__ = (
        CheckConstraint("role IN ('admin', 'viewer')", name="known_person_role"),
        CheckConstraint("status IN ('waiting', 'approved', 'rejected', 'removed')", name="known_person_status"),
        # Capitals don't count: "Raj" and "raj" are one person.
        Index("one_person_per_username", text("lower(username)"), unique=True),
        Index("one_person_per_email", text("lower(email)"), unique=True),
    )


class Login(Base):
    """One device a person is logged in on. They can be logged in on several at once."""

    __tablename__ = "logins"

    # Random, because it's what the browser's cookie holds: whoever knows it is logged in.
    id: Mapped[str] = mapped_column(Text, primary_key=True)
    person: Mapped[str] = mapped_column(ForeignKey("people.username"), nullable=False)
    logged_in_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    # The login ends a day after this.
    last_used_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
