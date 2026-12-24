"""What every table builds on."""
from datetime import datetime

from sqlalchemy import DateTime, FetchedValue, func
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class HasDates:
    """When a row was created and last changed."""

    # From the gateway's clock. The default is for rows typed by hand.
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    # Set by the database at every change, also one typed by hand (migration 0013). Never set it here.
    modified_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=FetchedValue())
