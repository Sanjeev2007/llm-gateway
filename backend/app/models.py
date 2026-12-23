"""The gateway's tables (from notes/design/07-schema.md)."""
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    Text,
    UniqueConstraint,
    false,
    text,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from app.request_ids import INVALID_APP


class Base(DeclarativeBase):
    pass


class Company(Base):
    """OpenAI, Anthropic and the fake provider. Filled from settings.yaml."""

    __tablename__ = "companies"

    # The name used in settings.yaml (e.g. "openai"), so the two can be matched.
    name: Mapped[str] = mapped_column(Text, primary_key=True)
    # Outage switch: whether an admin has marked it down right now.
    is_down: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=false())


def simple_name_sql(name: str) -> str:
    """SQL for an app's name with only its letters and numbers, in lowercase: 'Survey-Chat!' -> 'surveychat'."""
    return f"regexp_replace(lower({name}), '[^[:alnum:]]', '', 'g')"


SIMPLE_NAME_SQL = simple_name_sql("name")


class App(Base):
    __tablename__ = "apps"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    # A deleted app is kept, so old requests still show its name.
    deleted: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=false())
    requests_per_minute: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("60"))
    tokens_per_minute: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("60000"))
    # How many of its requests can run at once.
    max_running: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("5"))

    __table_args__ = (
        # "Survey chat" and "survey-chat" are one name, or their request IDs would look the same.
        # A deleted app's name stays taken.
        Index("one_app_per_simple_name", text(SIMPLE_NAME_SQL), unique=True),
        # INVALID_APP starts the request IDs of made-up keys.
        CheckConstraint(f"{SIMPLE_NAME_SQL} NOT IN ('', '{INVALID_APP}')", name="app_name_allowed"),
        CheckConstraint(
            "requests_per_minute > 0 AND tokens_per_minute > 0 AND max_running > 0", name="app_limits_above_zero"
        ),
    )


class Developer(Base):
    """Someone who works on an app and so has its key. Stored once, also when they work on several."""

    __tablename__ = "developers"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    email: Mapped[str] = mapped_column(Text, nullable=False)

    # Capitals don't count.
    __table_args__ = (Index("one_developer_per_email", text("lower(email)"), unique=True),)


class DeveloperApp(Base):
    """Who works on which app now. When they were added or removed is in the audit."""

    __tablename__ = "developer_app"

    developer_id: Mapped[int] = mapped_column(ForeignKey("developers.id"), primary_key=True)
    app_id: Mapped[int] = mapped_column(ForeignKey("apps.id"), primary_key=True)


class Key(Base):
    __tablename__ = "keys"

    # The key itself is encrypted and may be replaced, so an id is used instead.
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    # Stored locked (encrypted) with GATEWAY_KEY_SECRET from .env, so an admin can see it again.
    key: Mapped[str] = mapped_column(Text, nullable=False)
    # Which app the key belongs to. Must point at a real app (foreign key).
    app_id: Mapped[int] = mapped_column(ForeignKey("apps.id"), nullable=False)
    # Checked on every request, so a cancelled key stops working at once.
    cancelled: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=false())

    __table_args__ = (
        # One working key per app. Cancelled keys don't count.
        Index(
            "one_working_key_per_app",
            "app_id",
            unique=True,
            postgresql_where=text("cancelled = false"),
        ),
    )


class Request(Base):
    """One row per request an app sends, whatever happened to it."""

    __tablename__ = "requests"

    # e.g. survey-chat_20261221_101500_8f3k. Never changes, even if the app is renamed.
    request_id: Mapped[str] = mapped_column(Text, primary_key=True)
    # Which key sent it. Empty for a made-up key. The app is read through the key,
    # so the two can never disagree.
    key_id: Mapped[int | None] = mapped_column(ForeignKey("keys.id"))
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
    """One try at a company. A retry, or a try at the backup, is a part of its own, with its own cost."""

    __tablename__ = "parts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    request_id: Mapped[str] = mapped_column(ForeignKey("requests.request_id"), nullable=False)
    company: Mapped[str] = mapped_column(ForeignKey("companies.name"), nullable=False)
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


class Budget(Base):
    """One monthly budget per app per company."""

    __tablename__ = "budgets"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    app_id: Mapped[int] = mapped_column(ForeignKey("apps.id"), nullable=False)
    company: Mapped[str] = mapped_column(ForeignKey("companies.name"), nullable=False)
    monthly_amount: Mapped[Decimal] = mapped_column(Numeric, nullable=False)
    alert_amount: Mapped[Decimal | None] = mapped_column(Numeric)

    __table_args__ = (UniqueConstraint("app_id", "company", name="one_budget_per_app_company"),)


class BudgetMonth(Base):
    """One month of a budget, starting on its top-up day. Past months stay visible."""

    __tablename__ = "budget_months"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    budget_id: Mapped[int] = mapped_column(ForeignKey("budgets.id"), nullable=False)
    starts_on: Mapped[date] = mapped_column(Date, nullable=False)
    added: Mapped[Decimal] = mapped_column(Numeric, nullable=False)
    # Carried-over and reserved are deliberate copies so checking a budget on every
    # request doesn't have to add up every old month or every waiting request.
    carried_over: Mapped[Decimal] = mapped_column(Numeric, nullable=False, server_default=text("0"))
    spent: Mapped[Decimal] = mapped_column(Numeric, nullable=False, server_default=text("0"))
    reserved: Mapped[Decimal] = mapped_column(Numeric, nullable=False, server_default=text("0"))
    alert_sent: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=false())

    __table_args__ = (UniqueConstraint("budget_id", "starts_on", name="one_month_per_budget_start"),)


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


class AuditRecord(Base):
    """Who changed what, and when. The database refuses to change or delete a record (migration 0011)."""

    __tablename__ = "audit_records"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    # Empty when a request found a company down: no person did that.
    who: Mapped[str | None] = mapped_column(Text)
    what: Mapped[str] = mapped_column(Text, nullable=False)
    app_id: Mapped[int | None] = mapped_column(ForeignKey("apps.id"))
    company: Mapped[str | None] = mapped_column(ForeignKey("companies.name"))
    key_id: Mapped[int | None] = mapped_column(ForeignKey("keys.id"))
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
