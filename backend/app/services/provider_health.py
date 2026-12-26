"""Each provider's state: up, marked down by an admin, or failing by itself."""
from datetime import datetime, timedelta
from typing import Literal

from sqlalchemy import ColumnElement, case, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import read_dict
from app.models import AiProvider, RequestAttempt

FAILING_TRIES = 5
FAILING_WITHIN = timedelta(minutes=5)
# Longer than any try takes. The index is on when a try began, and what counts is when it ended.
LONGEST_TRY = timedelta(hours=1)

ProviderState = Literal["up", "down", "failing"]


def _keeps_failing(now: datetime) -> ColumnElement[bool]:
    """A provider whose 5 newest tries all failed, all within the last 5 minutes. It's still tried.

    A try is as new as its end, so one good reply ends it. "Written wrong" is left out: that's the app's mistake. So is
    a failed try without a kind: the gateway crashed during it.
    """
    since = now - FAILING_WITHIN
    newest = (
        select(
            RequestAttempt.ai_provider_id,
            RequestAttempt.is_failed,
            func.row_number()
            .over(
                partition_by=RequestAttempt.ai_provider_id,
                order_by=(RequestAttempt.ended_at.desc(), RequestAttempt.id.desc()),
            )
            .label("place"),
        )
        .where(
            RequestAttempt.created_at >= since - LONGEST_TRY,
            RequestAttempt.ended_at >= since,
            or_(~RequestAttempt.is_failed, RequestAttempt.failure_kind != "written_wrong"),
        )
        .subquery()
    )
    failing = (
        select(newest.c.ai_provider_id)
        .where(newest.c.place <= FAILING_TRIES)
        .group_by(newest.c.ai_provider_id)
        .having(func.count() == FAILING_TRIES, func.bool_and(newest.c.is_failed))
    )
    return AiProvider.id.in_(failing)


async def provider_states(session: AsyncSession, now: datetime) -> dict[str, ProviderState]:
    """Every provider's state, in one query. Marked down wins: then nothing is sent there, so nothing can fail."""
    state = case((AiProvider.is_down, "down"), (_keeps_failing(now), "failing"), else_="up")
    return await read_dict(session, select(AiProvider.name, state))
