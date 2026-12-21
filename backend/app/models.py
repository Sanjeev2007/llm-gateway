"""Tables: Companies, Apps, Keys (from notes/07-schema.md)."""
from sqlalchemy import Boolean, ForeignKey, Index, Integer, Text, false, text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class Company(Base):
    """OpenAI, Anthropic and the fake provider. Filled from settings.yaml."""

    __tablename__ = "companies"

    # Name used in settings.yaml (e.g. "openai"). Decided 21 Dec (batch 3, 1a).
    name: Mapped[str] = mapped_column(Text, primary_key=True)
    # Outage switch: whether an admin has marked it down right now (Q37).
    is_down: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=false())


class App(Base):
    __tablename__ = "apps"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    # Unique: a second app with a taken name is refused (Q109, Q111).
    name: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    # A deleted app is kept, so old requests still show its name (Q110).
    deleted: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=false())


class Key(Base):
    __tablename__ = "keys"

    # The key itself is encrypted and may be replaced, so an id is used instead.
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    # The key, stored locked (encrypted) with GATEWAY_KEY_SECRET from .env (Q9).
    key: Mapped[str] = mapped_column(Text, nullable=False)
    # Which app the key belongs to. Must point at a real app (foreign key).
    app_id: Mapped[int] = mapped_column(ForeignKey("apps.id"), nullable=False)
    # Whether the key has been cancelled. Checked on every request (Q47).
    cancelled: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=false())

    __table_args__ = (
        # One working key per app (17/18 Dec). Cancelled keys don't count.
        Index(
            "one_working_key_per_app",
            "app_id",
            unique=True,
            postgresql_where=text("cancelled = false"),
        ),
    )
