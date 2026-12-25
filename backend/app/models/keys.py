"""The apps' gateway keys."""
from sqlalchemy import Boolean, ForeignKey, Index, Integer, Text, UniqueConstraint, false, text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, HasDates


class GatewayKey(HasDates, Base):
    __tablename__ = "gateway_keys"

    # The key itself is encrypted and may be replaced, so an id is used instead.
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    # Which app the key belongs to. Must point at a real app (foreign key).
    app_id: Mapped[int] = mapped_column(ForeignKey("apps.id"), nullable=False)
    # Locked with GATEWAY_KEY_SECRET from .env, so an admin can see the key again.
    encrypted_key: Mapped[str] = mapped_column(Text, nullable=False)
    # Finds the key of a request. Empty only for an old key that couldn't be unlocked: no request finds that one.
    key_fingerprint: Mapped[str | None] = mapped_column(Text)
    # Checked on every request, so a cancelled key stops working at once.
    is_cancelled: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=false())

    __table_args__ = (
        UniqueConstraint("key_fingerprint", name="one_key_per_fingerprint"),
        # One working key per app. Cancelled keys don't count.
        Index(
            "one_working_key_per_app",
            "app_id",
            unique=True,
            postgresql_where=text("is_cancelled = false"),
        ),
    )
