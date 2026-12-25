"""The gateway's clock. Everything that needs the time asks here (laptop's local time)."""
from datetime import date, datetime, time


def day_start(day: date) -> datetime:
    """When this day begins on the gateway's clock, whatever time zone the database is in."""
    return datetime.combine(day, time.min).astimezone()


class Clock:
    def __init__(self, today: date | None = None) -> None:
        self._today = today

    def now(self) -> datetime:
        current = datetime.now().astimezone()
        if self._today is None:
            return current
        return datetime.combine(self._today, current.timetz())

    def today(self) -> date:
        return self._today if self._today is not None else datetime.now().astimezone().date()
