"""The apps' gateway keys."""
from sqlalchemy import Boolean, ForeignKey, Index, Integer, Text, false, text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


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
