"""The timeframe picked on a page: the moments it starts and ends at.

An address takes it in one line, with its own default: `span: timeframe_or("week")`, then `start, end = span`.
"""
from datetime import date, datetime, time, timedelta
from typing import Annotated, Literal

from fastapi import Depends, Query, Request

from app.core.clock import day_start
from app.core.dashboard_errors import bad_request

LASTS = {
    "hour": timedelta(hours=1),
    "day": timedelta(days=1),
    "3-days": timedelta(days=3),
    "week": timedelta(days=7),
    "month": timedelta(days=30),
}
Choice = Literal["hour", "day", "3-days", "week", "month", "custom"]
# Nothing is older than 2000, and "the period before" a timeframe then still is a date. The very last day there
# is can't be turned into the gateway's local time.
Day = Annotated[date | None, Query(ge=date(2000, 1, 1), le=date(9999, 12, 30))]


def start_and_end(
    choice: Choice, first_day: date | None, last_day: date | None, now: datetime
) -> tuple[datetime, datetime]:
    """`first_day` and `last_day` count only for "custom", and both days count fully."""
    if choice != "custom":
        return now - LASTS[choice], now
    if first_day is None or last_day is None:
        raise bad_request("A custom timeframe needs both From and To")
    if last_day < first_day:
        raise bad_request("To can't be before From")
    if first_day > now.date():
        raise bad_request("From can't be after today")
    # The days are in the gateway's own time zone, which is what astimezone() takes a plain time to be in.
    start = day_start(first_day)
    # Never past now: hours still to come would lower "requests per minute".
    end = now if last_day >= now.date() else datetime.combine(last_day, time.max).astimezone()
    return start, end


def timeframe_or(default: Choice):
    """The parameters `timeframe`, `from` and `to` of an address, as its start and end."""

    def read(
        request: Request,
        timeframe: Choice = default,
        first_day: Annotated[Day, Query(alias="from")] = None,
        last_day: Annotated[Day, Query(alias="to")] = None,
    ) -> tuple[datetime, datetime]:
        return start_and_end(timeframe, first_day, last_day, request.app.state.clock.now())

    return Depends(read)
