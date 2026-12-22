"""The gateway's clock. Everything that needs the time asks here."""
from datetime import UTC, datetime


class Clock:
    def now(self) -> datetime:
        return datetime.now(UTC)
