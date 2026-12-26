"""An app's limits: requests a minute, tokens a minute and requests at once (US-15)."""
from datetime import datetime, timedelta
import math

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import too_many_requests
from app.models import App, GatewayKey, Request

MINUTE = timedelta(minutes=1)


def _seconds_until_a_minute_after(moment: datetime, now: datetime) -> int:
    return math.ceil((moment + MINUTE - now).total_seconds())


async def _check_requests(session: AsyncSession, app: App, now: datetime) -> None:
    # The app is at its limit of 60 when a 60th newest request is in the last minute. Once that one is a minute
    # old there's room again. So this one row says both whether to refuse and for how long.
    fills_the_limit = await session.scalar(
        select(Request.created_at)
        .join(GatewayKey)
        .where(
            GatewayKey.app_id == app.id,
            # Or an app that keeps trying would never get through again.
            Request.status != "refused",
            Request.created_at > now - MINUTE,
            # If the clock was put back, requests from "later" would block the app until then.
            Request.created_at <= now,
        )
        .order_by(Request.created_at.desc())
        .offset(app.max_requests_per_minute - 1)
        .limit(1)
    )
    if fills_the_limit is not None:
        raise too_many_requests("requests", _seconds_until_a_minute_after(fills_the_limit, now))


async def check_limits(session: AsyncSession, app_id: int, now: datetime) -> None:
    """Refuse the request with a GatewayError if its app is at one of its limits.

    It's called in the transaction that saves the request as started, with the app's row already locked, so that two
    requests at the same moment can't both take the last place.
    """
    app = await session.get_one(App, app_id)
    await _check_requests(session, app, now)
