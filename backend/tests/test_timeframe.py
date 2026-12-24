"""Task 132: the start and end of each timeframe, and the parameters an address takes it from."""
from datetime import date, datetime, timedelta
import time

from fastapi import FastAPI
import httpx
import pytest

from app.core.clock import Clock
from app.core.dashboard_errors import DashboardError, add_error_answers
from app.core.timeframe import start_and_end, timeframe_or


def local(*moment):
    """A moment on the gateway's own clock."""
    return datetime(*moment).astimezone()


NOW = local(2026, 12, 24, 15, 30)


@pytest.fixture
def berlin(monkeypatch):
    """The gateway's time zone for one test: its clocks go forward on 29 March 2026 and back on 25 October."""
    monkeypatch.setenv("TZ", "Europe/Berlin")
    time.tzset()
    yield
    monkeypatch.undo()
    time.tzset()


@pytest.mark.parametrize(
    "choice, lasts",
    [
        ("hour", timedelta(hours=1)),
        ("day", timedelta(hours=24)),
        ("3-days", timedelta(hours=72)),
        ("week", timedelta(hours=168)),
        ("month", timedelta(hours=720)),
    ],
)
def test_a_fixed_choice_ends_now_and_ignores_the_days(choice, lasts):
    assert start_and_end(choice, date(2026, 1, 5), date(2026, 1, 1), NOW) == (NOW - lasts, NOW)


def test_custom_covers_both_days_fully():
    start, end = start_and_end("custom", date(2026, 12, 20), date(2026, 12, 22), NOW)
    assert (start, end) == (local(2026, 12, 20), local(2026, 12, 22, 23, 59, 59, 999999))


def test_custom_of_one_day_is_that_day():
    start, end = start_and_end("custom", date(2026, 12, 20), date(2026, 12, 20), NOW)
    assert (start, end) == (local(2026, 12, 20), local(2026, 12, 20, 23, 59, 59, 999999))


@pytest.mark.parametrize("last_day", [date(2026, 12, 24), date(2026, 12, 31)])
def test_custom_that_reaches_today_or_later_ends_now(last_day):
    assert start_and_end("custom", date(2026, 12, 24), last_day, NOW) == (local(2026, 12, 24), NOW)


@pytest.mark.parametrize(
    "day, hours", [(date(2026, 3, 29), 23), (date(2026, 10, 25), 25)], ids=["forward", "back"]
)
def test_a_day_when_the_clocks_change_is_as_long_as_it_was(berlin, day, hours):
    start, end = start_and_end("custom", day, day, local(2026, 12, 24, 12))
    assert end - start == timedelta(hours=hours) - timedelta(microseconds=1)


def test_the_smallest_and_largest_days_work():
    assert start_and_end("custom", date(2000, 1, 1), date(9999, 12, 30), NOW) == (local(2000, 1, 1), NOW)


@pytest.mark.parametrize(
    "first_day, last_day, message",
    [
        (date(2026, 12, 20), date(2026, 12, 19), "To can't be before From"),
        (None, date(2026, 12, 19), "A custom timeframe needs both From and To"),
        (date(2026, 12, 19), None, "A custom timeframe needs both From and To"),
        (None, None, "A custom timeframe needs both From and To"),
        (date(2026, 12, 25), date(2026, 12, 26), "From can't be after today"),
    ],
)
def test_a_custom_timeframe_that_makes_no_sense_is_refused(first_day, last_day, message):
    with pytest.raises(DashboardError) as refusal:
        start_and_end("custom", first_day, last_day, NOW)
    assert (refusal.value.http_status, refusal.value.message) == (400, message)


async def ask(**params):
    """An address whose default is one week, on a gateway where today is 20 Dec 2026."""
    app = FastAPI()
    app.state.clock = Clock(today=date(2026, 12, 20))
    add_error_answers(app)

    @app.get("/span")
    def span(span: tuple[datetime, datetime] = timeframe_or("week")) -> dict:
        start, end = span
        return {"start": start.date(), "end": end.date(), "hours": (end - start).total_seconds() / 3600}

    async with httpx.AsyncClient(transport=httpx.ASGITransport(app), base_url="http://gateway") as client:
        answer = await client.get("/span", params=params)
    return answer.status_code, answer.json()


async def test_an_address_takes_its_own_default_and_the_gateways_today():
    assert await ask() == (200, {"start": "2026-12-13", "end": "2026-12-20", "hours": 168})


async def test_an_address_takes_a_choice():
    assert (await ask(timeframe="hour"))[1]["hours"] == 1


async def test_an_address_takes_from_and_to():
    status, span = await ask(**{"timeframe": "custom", "from": "2026-12-14", "to": "2026-12-15"})
    assert (status, span["start"], span["end"]) == (200, "2026-12-14", "2026-12-15")


async def test_from_and_to_without_custom_do_not_count():
    assert (await ask(**{"from": "2026-12-14", "to": "2026-12-15"}))[1]["start"] == "2026-12-13"


async def test_an_address_takes_the_earliest_day():
    status, span = await ask(**{"timeframe": "custom", "from": "2000-01-01", "to": "2000-01-01"})
    assert (status, span["start"]) == (200, "2000-01-01")


@pytest.mark.parametrize(
    "params",
    [
        {"timeframe": "year"},
        {"timeframe": "custom", "from": "14 Dec", "to": "2026-12-15"},
        {"timeframe": "custom", "from": "1999-12-31", "to": "2026-12-15"},
        {"timeframe": "custom", "from": "0202-12-14", "to": "2026-12-15"},
        {"timeframe": "custom", "from": "2026-12-14", "to": "9999-12-31"},
        {"timeframe": "custom", "from": "2026-12-15", "to": "2026-12-14"},
    ],
)
async def test_an_address_refuses_a_wrong_value_with_a_message(params):
    status, body = await ask(**params)
    assert (status, body["error"]["type"]) == (400, "bad_request")
    assert body["error"]["message"]
