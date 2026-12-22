"""The gateway's clock. Everything that needs the time asks here."""
from datetime import UTC, date, datetime


class Clock:
    def __init__(self, today: date | None = None) -> None:
        self._today = today

    def now(self) -> datetime:
        current = datetime.now(UTC)
        if self._today is None:
            return current
        return datetime.combine(self._today, current.timetz())

    def today(self) -> date:
        return self._today if self._today is not None else datetime.now(UTC).date()
