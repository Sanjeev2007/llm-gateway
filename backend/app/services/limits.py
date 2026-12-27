"""An app's limits: requests a minute, tokens a minute and requests at once (US-15)."""
from datetime import datetime, timedelta
import math

from sqlalchemy import ColumnElement, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import too_many_at_once, too_many_requests
from app.core.settings import ReplyTimeouts
from app.models import App, GatewayKey, Request, RequestAttempt

MINUTE = timedelta(minutes=1)
CLOSEST = 5  # how many apps the Live map's headroom names


def longest_request(timeouts: ReplyTimeouts) -> timedelta:
    """An older request can't still be running, or have a try that ended in the last minute. One that says "started" for
    longer couldn't be saved when it ended.

    It has at most 3 tries, each given up on after `total` seconds. The 2 minutes are for the steps around them."""
    return timedelta(seconds=3 * timeouts.total) + 2 * MINUTE


def _counted_a_minute(now: datetime) -> list[ColumnElement[bool]]:
    """Which requests count towards requests a minute: the limit and the Live map's headroom both go by these."""
    return [
        # Or an app that keeps trying would never get through again.
        Request.status != "refused",
        Request.created_at > now - MINUTE,
        # If the clock was put back, requests from "later" would block the app until then.
        Request.created_at <= now,
    ]


def _seconds_until_a_minute_after(moment: datetime, now: datetime) -> int:
    return math.ceil((moment + MINUTE - now).total_seconds())


async def _check_requests(session: AsyncSession, app: App, now: datetime) -> None:
    # The app is at its limit of 60 when a 60th newest request is in the last minute. Once that one is a minute
    # old there's room again. So this one row says both whether to refuse and for how long.
    fills_the_limit = await session.scalar(
        select(Request.created_at)
        .join(GatewayKey)
        .where(GatewayKey.app_id == app.id, *_counted_a_minute(now))
        .order_by(Request.created_at.desc())
        .offset(app.max_requests_per_minute - 1)
        .limit(1)
    )
    if fills_the_limit is not None:
        raise too_many_requests("requests", _seconds_until_a_minute_after(fills_the_limit, now))


async def _check_tokens(session: AsyncSession, app: App, now: datetime, longest: timedelta) -> None:
    # Of the tries that ended in the last minute, each with the tokens of all that ended after it and its own.
    # A try that the gateway crashed during has no tokens: it counts as none.
    tokens = func.coalesce(RequestAttempt.input_tokens, 0) + func.coalesce(RequestAttempt.output_tokens, 0)
    tries = (
        select(RequestAttempt.ended_at, func.sum(tokens).over(order_by=RequestAttempt.ended_at.desc()).label("tokens"))
        .join(Request)
        .join(GatewayKey)
        .where(
            GatewayKey.app_id == app.id,
            RequestAttempt.created_at > now - longest,  # for the index
            RequestAttempt.ended_at > now - MINUTE,
            RequestAttempt.ended_at <= now,
        )
        .subquery()
    )
    # The newest try with which the limit is reached: once it's a minute old, what's left is under the limit.
    fills_the_limit = await session.scalar(
        select(func.max(tries.c.ended_at)).where(tries.c.tokens >= app.max_tokens_per_minute)
    )
    if fills_the_limit is not None:
        raise too_many_requests("tokens", _seconds_until_a_minute_after(fills_the_limit, now))


async def _check_running(session: AsyncSession, app: App, now: datetime, longest: timedelta) -> None:
    running = await session.scalar(
        select(func.count())
        .select_from(Request)
        .join(GatewayKey)
        .where(
            GatewayKey.app_id == app.id,
            Request.status == "started",
            Request.created_at > now - longest,
        )
    )
    if running >= app.max_running_requests:
        raise too_many_at_once()


async def closest_to_their_limit(session: AsyncSession, now: datetime) -> list[dict]:
    """The 5 apps closest to their requests a minute, each with its requests of the last minute and its limit.
    Apps that sent nothing that counts aren't there, and neither are deleted ones."""
    count = func.count()
    query = (
        select(App.id, App.name, count.label("requests"), App.max_requests_per_minute.label("limit"))
        .select_from(Request)
        .join(GatewayKey)
        .join(App)
        .where(*_counted_a_minute(now), ~App.is_deleted)
        .group_by(App.id)
        # By the share of its limit, then the busier one.
        .order_by((count / App.max_requests_per_minute).desc(), count.desc(), func.lower(App.name))
        .limit(CLOSEST)
    )
    return [dict(row) for row in (await session.execute(query)).mappings()]


async def check_limits(session: AsyncSession, app_id: int, now: datetime, timeouts: ReplyTimeouts) -> None:
    """Refuse the request with a GatewayError if its app is at one of its limits.

    It's called in the transaction that saves the request as started, with the app's row already locked, so that two
    requests at the same moment can't both take the last place.
    """
    app = await session.get_one(App, app_id)
    await _check_requests(session, app, now)
    await _check_tokens(session, app, now, longest_request(timeouts))
    await _check_running(session, app, now, longest_request(timeouts))
