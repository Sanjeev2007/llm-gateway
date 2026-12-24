"""The companies that answer requests."""
from sqlalchemy import Boolean, Text, false
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class Company(Base):
    """OpenAI, Anthropic and the fake provider. Filled from settings.yaml."""

    __tablename__ = "companies"

    # The name used in settings.yaml (e.g. "openai"), so the two can be matched.
    name: Mapped[str] = mapped_column(Text, primary_key=True)
    # Outage switch: whether an admin has marked it down right now.
    is_down: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=false())
