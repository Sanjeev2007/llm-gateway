"""The gateway's clock. Everything that needs the time asks here."""
from datetime import datetime, timezone


class Clock:
    def now(self) -> datetime:
        return datetime.now(timezone.utc)
