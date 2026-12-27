"""The request log: each request, each try at a provider and each check it went through."""
from datetime import datetime
from decimal import Decimal

from sqlalchemy import Boolean, DateTime, Enum, ForeignKey, Index, Integer, Numeric, Text, UniqueConstraint, false
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, HasDates


class Request(HasDates, Base):
    """One row per request an app sends, whatever happened to it. `created_at` is when it arrived."""

    __tablename__ = "requests"

    # Only for links inside the database. Apps and the dashboard know a request by its `request_code`.
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    # Which key sent it. Empty for a made-up key. The app is read through the key,
    # so the two can never disagree.
    gateway_key_id: Mapped[int | None] = mapped_column(ForeignKey("gateway_keys.id"))
    # e.g. survey-chat_20261221_101500_8f3k. Never changes, even if the app is renamed.
    request_code: Mapped[str] = mapped_column(Text, nullable=False)
    prompt: Mapped[str] = mapped_column(Text, nullable=False)
    reply: Mapped[str | None] = mapped_column(Text)
    # Empty when no reply came back. Time taken is worked out from the two times, not stored.
    replied_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(
        Enum("started", "done", "failed", "refused", name="request_status"), nullable=False
    )
    # Why it was refused or failed, in plain words.
    status_reason: Mapped[str | None] = mapped_column(Text)

    __table_args__ = (
        UniqueConstraint("request_code", name="one_request_per_code"),
        Index("requests_status", "status"),
        Index("requests_key_created_at", "gateway_key_id", "created_at"),
        Index("requests_created_at", "created_at"),
    )


# What kind of failure ended a try. It decides what comes next.
FAILURE_KINDS = ("hiccup", "too_fast", "out_of_money", "written_wrong", "silent", "key_refused")
# What cut off a try that didn't fail at its provider. It has no kind, and one of these as its message.
APP_HUNG_UP = "the app hung up"
GATEWAY_STOPPED = "the gateway was stopped"


class RequestAttempt(HasDates, Base):
    """One try at a provider, from `created_at` to `ended_at`.

    A retry, or a try at the backup, is an attempt of its own, with its own cost.
    """

    __tablename__ = "request_attempts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    request_id: Mapped[int] = mapped_column(ForeignKey("requests.id"), nullable=False)
    ai_provider_id: Mapped[int] = mapped_column(ForeignKey("ai_providers.id"), nullable=False)
    # Which month its money was reserved in. That month is charged, also after a newer one has begun.
    budget_month_id: Mapped[int | None] = mapped_column(ForeignKey("budget_months.id"))
    # Model and prices are empty when the try failed before writing anything: no model answered.
    model_name: Mapped[str | None] = mapped_column(Text)
    input_tokens: Mapped[int | None] = mapped_column(Integer)
    output_tokens: Mapped[int | None] = mapped_column(Integer)
    # Real prices when the request was sent, in dollars, as in settings.yaml.
    # Numeric without a size keeps every decimal.
    input_price_per_million: Mapped[Decimal | None] = mapped_column(Numeric)
    output_price_per_million: Mapped[Decimal | None] = mapped_column(Numeric)
    # What was reserved for it. The budget holds it until the try has ended. Empty on tries from before budgets.
    reserved_amount: Mapped[Decimal | None] = mapped_column(Numeric)
    real_cost: Mapped[Decimal | None] = mapped_column(Numeric)
    # Empty when the real price list is in use.
    demo_cost: Mapped[Decimal | None] = mapped_column(Numeric)
    # Empty if it didn't fail, if it was cut off, if the gateway crashed during it, and on failed tries from before
    # kinds were saved.
    failure_kind: Mapped[str | None] = mapped_column(Enum(*FAILURE_KINDS, name="request_attempt_failure_kind"))
    error_message: Mapped[str | None] = mapped_column(Text)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    is_failed: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=false())

    __table_args__ = (
        Index("request_attempts_request", "request_id"),
        Index("request_attempts_created_at", "created_at"),
        # For when a budget was last used. With the request, so that this is read from the index alone.
        Index("request_attempts_budget_month", "budget_month_id", "request_id"),
    )


# What a request is checked for. Key and limits belong to the request, reserve and settle to a try.
CHECK_NAMES = ("key", "limits", "reserve", "settle")


class RequestCheck(HasDates, Base):
    """One check of a request, from `created_at` to `ended_at`."""

    __tablename__ = "request_checks"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    request_id: Mapped[int] = mapped_column(ForeignKey("requests.id"), nullable=False)
    # Which try a reserve or a settle was for. Empty for key and limits, and for a reserve that failed: then no try
    # was started.
    request_attempt_id: Mapped[int | None] = mapped_column(ForeignKey("request_attempts.id"))
    name: Mapped[str] = mapped_column(Enum(*CHECK_NAMES, name="request_check_name"), nullable=False)
    ended_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    is_passed: Mapped[bool] = mapped_column(Boolean, nullable=False)

    __table_args__ = (
        Index("request_checks_request", "request_id"),
        Index("request_checks_request_attempt", "request_attempt_id"),  # for deleting tries
    )
