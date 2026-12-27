"""Each provider's state: up, marked down by an admin, or failing by itself."""
from datetime import datetime, timedelta
from typing import Literal

from sqlalchemy import ColumnElement, and_, case, false, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import read_dict
from app.models import APP_HUNG_UP, GATEWAY_STOPPED, AiProvider, AuditRecord, RequestAttempt

FAILING_TRIES = 5
FAILING_WITHIN = timedelta(minutes=5)
# Longer than any try takes. The index is on when a try began, and what counts is when it ended.
LONGEST_TRY = timedelta(hours=1)
# How far back "failing since" looks. The box says "for over an hour" beyond an hour, so a failure in the hour before
# that one has to be found. Anything older isn't the outage that's going on.
SINCE_WITHIN = timedelta(hours=2)

ProviderState = Literal["up", "down", "failing"]


# A try that ended because the app hung up or the gateway was stopped. That's not the provider's failure.
WAS_CUT_OFF = func.coalesce(RequestAttempt.error_message.in_((APP_HUNG_UP, GATEWAY_STOPPED)), false())
# A try that says something about its provider: "written wrong" is the app's mistake, and a failed try without a kind
# was cut off, or the gateway crashed during it.
SAYS_SOMETHING = or_(~RequestAttempt.is_failed, RequestAttempt.failure_kind != "written_wrong")


def _keeps_failing(now: datetime) -> ColumnElement[bool]:
    """A provider whose 5 newest tries all failed, all within the last 5 minutes. It's still tried.

    A try is as new as its end, so one good reply ends it.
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
            SAYS_SOMETHING,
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


async def states_since(session: AsyncSession, states: dict[str, ProviderState], now: datetime) -> dict[str, datetime]:
    """When each provider's state began, from what's saved anyway. Marked down, and up again: the audit's record of it,
    so a provider that was never marked up has none. Failing: its first failed try of the last 2 hours that came after
    its last good one and after an admin's newest switch."""
    switches = await session.execute(
        select(AiProvider.name, AuditRecord.action, func.max(AuditRecord.created_at))
        .join(AuditRecord, AuditRecord.ai_provider_id == AiProvider.id)
        .where(AuditRecord.action.in_(["provider_marked_down", "provider_marked_up"]))
        .group_by(AiProvider.name, AuditRecord.action)
    )
    switched = {(name, action): when for name, action, when in switches}
    since = {
        name: switched[name, f"provider_marked_{state}"]
        for name, state in states.items()
        if (name, f"provider_marked_{state}") in switched
    }
    failing = [name for name, state in states.items() if state == "failing"]
    if not failing:
        return since
    window = now - SINCE_WITHIN
    # Each one's own start: the window's, or its newest switch.
    starts = {name: window for name in failing}
    for (name, _), when in switched.items():
        if name in starts:
            starts[name] = max(starts[name], when)
    after_start = [
        and_(AiProvider.name == name, RequestAttempt.ended_at > start) for name, start in starts.items()
    ]
    tries = (
        select(
            AiProvider.name,
            RequestAttempt.ended_at,
            RequestAttempt.is_failed,
            func.max(RequestAttempt.ended_at)
            .filter(~RequestAttempt.is_failed)
            .over(partition_by=AiProvider.name)
            .label("good_at"),
        )
        .join(RequestAttempt, RequestAttempt.ai_provider_id == AiProvider.id)
        .where(RequestAttempt.created_at >= window - LONGEST_TRY, SAYS_SOMETHING, or_(*after_start))
        .subquery()
    )
    began = await read_dict(
        session,
        select(tries.c.name, func.min(tries.c.ended_at))
        .where(tries.c.is_failed, or_(tries.c.good_at.is_(None), tries.c.ended_at > tries.c.good_at))
        .group_by(tries.c.name),
    )
    return since | began
