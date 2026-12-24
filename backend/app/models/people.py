"""Dashboard accounts and their logins."""
from datetime import datetime

from sqlalchemy import DateTime, Enum, ForeignKey, Index, Integer, Text, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, HasDates


class DashboardUser(HasDates, Base):
    """Everyone with a dashboard account. A removed person is kept, so the audit still shows their name."""

    __tablename__ = "dashboard_users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    # Can't be changed once signed up.
    username: Mapped[str] = mapped_column(Text, nullable=False)
    email: Mapped[str] = mapped_column(Text, nullable=False)
    # Never the password itself.
    password_hash: Mapped[str] = mapped_column(Text, nullable=False)
    role: Mapped[str] = mapped_column(Enum("admin", "viewer", name="dashboard_user_role"), nullable=False)
    status: Mapped[str] = mapped_column(
        Enum("waiting", "approved", "rejected", "removed", name="dashboard_user_status"), nullable=False
    )

    __table_args__ = (
        # The audit names people by exactly this text.
        UniqueConstraint("username", name="one_user_per_exact_username"),
        # Capitals don't count: "Raj" and "raj" are one person.
        Index("one_user_per_username", text("lower(username)"), unique=True),
        Index("one_user_per_email", text("lower(email)"), unique=True),
    )


class Login(HasDates, Base):
    """One device a person is logged in on. They can be logged in on several at once."""

    __tablename__ = "logins"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    dashboard_user_id: Mapped[int] = mapped_column(ForeignKey("dashboard_users.id"), nullable=False)
    # Random, because it's what the browser's cookie holds: whoever knows it is logged in.
    cookie_secret: Mapped[str] = mapped_column(Text, nullable=False)
    # The login ends a day after this.
    last_used_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    __table_args__ = (UniqueConstraint("cookie_secret", name="one_login_per_cookie_secret"),)
