"""The request log: each request, and each try at a provider."""
from datetime import datetime
from decimal import Decimal

from sqlalchemy import Boolean, CheckConstraint, DateTime, ForeignKey, Index, Integer, Numeric, Text, false
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class Request(Base):
    """One row per request an app sends, whatever happened to it."""

    __tablename__ = "requests"

    # e.g. survey-chat_20261221_101500_8f3k. Never changes, even if the app is renamed.
    request_id: Mapped[str] = mapped_column(Text, primary_key=True)
    # Which key sent it. Empty for a made-up key. The app is read through the key,
    # so the two can never disagree.
    key_id: Mapped[int | None] = mapped_column(ForeignKey("gateway_keys.id"))
    status: Mapped[str] = mapped_column(Text, nullable=False)
    # Why it was refused or failed, in plain words.
    reason: Mapped[str | None] = mapped_column(Text)
    prompt: Mapped[str] = mapped_column(Text, nullable=False)
    reply: Mapped[str | None] = mapped_column(Text)
    # Empty when nothing was reserved (e.g. refused before the budget check passed).
    reserved_amount: Mapped[Decimal | None] = mapped_column(Numeric)
    budget_month_id: Mapped[int | None] = mapped_column(ForeignKey("budget_months.id"))
    sent_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    # Empty when no reply came back. Time taken is worked out from the two times, not stored.
    received_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    __table_args__ = (
        CheckConstraint("status IN ('started', 'done', 'failed', 'refused')", name="known_request_status"),
        Index("requests_status", "status"),
        Index("requests_key_sent_at", "key_id", "sent_at"),
        Index("requests_sent_at", "sent_at"),
    )


class Part(Base):
    """One try at a provider. A retry, or a try at the backup, is a part of its own, with its own cost."""

    __tablename__ = "parts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    request_id: Mapped[str] = mapped_column(ForeignKey("requests.request_id"), nullable=False)
    company: Mapped[str] = mapped_column(ForeignKey("ai_providers.name"), nullable=False)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    failed: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=false())
    error: Mapped[str | None] = mapped_column(Text)
    # Model and prices are empty when the try failed before writing anything: no model answered.
    model: Mapped[str | None] = mapped_column(Text)
    tokens_in: Mapped[int | None] = mapped_column(Integer)
    tokens_out: Mapped[int | None] = mapped_column(Integer)
    # Real prices when the request was sent, in dollars per 1 million tokens, as in
    # settings.yaml. Numeric without a size keeps every decimal.
    input_price: Mapped[Decimal | None] = mapped_column(Numeric)
    output_price: Mapped[Decimal | None] = mapped_column(Numeric)
    real_cost: Mapped[Decimal | None] = mapped_column(Numeric)
    # Empty when the real price list is in use.
    demo_cost: Mapped[Decimal | None] = mapped_column(Numeric)

    __table_args__ = (Index("parts_request", "request_id"),)
