"""The providers that answer requests."""
from sqlalchemy import Boolean, Integer, ScalarSelect, Text, UniqueConstraint, false, select
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, HasDates


class AiProvider(HasDates, Base):
    """OpenAI, Anthropic and the fake provider. Filled from settings.yaml."""

    __tablename__ = "ai_providers"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    # The name used in settings.yaml (e.g. "openai"), so the two can be matched.
    name: Mapped[str] = mapped_column(Text, nullable=False)
    # Outage switch: whether an admin has marked it down right now.
    is_down: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=false())

    __table_args__ = (UniqueConstraint("name", name="one_provider_per_name"),)


def provider_id(name: str) -> ScalarSelect[int]:
    """The id of the provider with this name, for use inside another query."""
    return select(AiProvider.id).where(AiProvider.name == name).scalar_subquery()
