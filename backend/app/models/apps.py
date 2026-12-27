"""Apps and the developers who work on them."""
from sqlalchemy import Boolean, CheckConstraint, ForeignKey, Index, Integer, Text, UniqueConstraint, false, text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.request_ids import INVALID_APP
from app.models.base import Base, HasDates


def simple_name_sql(name: str) -> str:
    """SQL for an app's name with only its letters and numbers, in lowercase: 'Survey-Chat!' -> 'surveychat'."""
    return f"regexp_replace(lower({name}), '[^[:alnum:]]', '', 'g')"


SIMPLE_NAME_SQL = simple_name_sql("name")


class App(HasDates, Base):
    __tablename__ = "apps"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    max_requests_per_minute: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("60"))
    max_tokens_per_minute: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("60000"))
    # How many of its requests can run at once.
    max_running_requests: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("5"))
    # The model of a request that names none. A new app gets the settings file's default_model: the database's own
    # is for a row added without one.
    default_model_name: Mapped[str] = mapped_column(Text, nullable=False, server_default="gpt-6-luna")
    # A deleted app is kept, so old requests still show its name.
    is_deleted: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=false())

    __table_args__ = (
        # "Survey chat" and "survey-chat" are one name, or their request IDs would look the same.
        # A deleted app's name stays taken.
        Index("one_app_per_simple_name", text(SIMPLE_NAME_SQL), unique=True),
        # INVALID_APP starts the request IDs of made-up keys.
        CheckConstraint(f"{SIMPLE_NAME_SQL} NOT IN ('', '{INVALID_APP}')", name="app_name_allowed"),
        CheckConstraint(
            "max_requests_per_minute > 0 AND max_tokens_per_minute > 0 AND max_running_requests > 0",
            name="app_limits_above_zero",
        ),
    )


class Developer(HasDates, Base):
    """Someone who works on an app and so has its key. Stored once, also when they work on several."""

    __tablename__ = "developers"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    email: Mapped[str] = mapped_column(Text, nullable=False)

    # Capitals don't count.
    __table_args__ = (Index("one_developer_per_email", text("lower(email)"), unique=True),)


class AppDeveloper(HasDates, Base):
    """Who works on which app now. When they were added or removed is in the audit."""

    __tablename__ = "app_developers"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    app_id: Mapped[int] = mapped_column(ForeignKey("apps.id"), nullable=False)
    developer_id: Mapped[int] = mapped_column(ForeignKey("developers.id"), nullable=False)

    __table_args__ = (UniqueConstraint("app_id", "developer_id", name="developer_once_per_app"),)
