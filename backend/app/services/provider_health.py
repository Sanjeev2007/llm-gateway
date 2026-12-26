"""Each provider's state: up, marked down by an admin, or failing by itself."""
from datetime import datetime, timedelta
from typing import Literal

from sqlalchemy import ColumnElement, case, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import read_dict
from app.models import AiProvider, AuditRecord, RequestAttempt

FAILING_TRIES = 5
FAILING_WITHIN = timedelta(minutes=5)
# Longer than any try takes. The index is on when a try began, and what counts is when it ended.
LONGEST_TRY = timedelta(hours=1)

ProviderState = Literal["up", "down", "failing"]


# A try that says something about its provider: "written wrong" is the app's mistake, and a failed try without a kind
# is one during which the gateway crashed.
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


async def states_since(session: AsyncSession, states: dict[str, ProviderState]) -> dict[str, datetime]:
    """When each provider's state began, from what's saved anyway. Marked down, and up again: the audit's record of it,
    so a provider that was never marked up has none. Failing: its first try that failed after its last good one."""
    switched = await session.execute(
        select(AiProvider.name, AuditRecord.action, func.max(AuditRecord.created_at))
        .join(AuditRecord, AuditRecord.ai_provider_id == AiProvider.id)
        .where(AuditRecord.action.in_(["provider_marked_down", "provider_marked_up"]))
        .group_by(AiProvider.name, AuditRecord.action)
    )
    since = {name: when for name, action, when in switched if action == f"provider_marked_{states[name]}"}
    failing = [name for name, state in states.items() if state == "failing"]
    if not failing:
        return since
    good = (
        select(RequestAttempt.ai_provider_id, func.max(RequestAttempt.ended_at).label("at"))
        .where(~RequestAttempt.is_failed, RequestAttempt.ended_at.is_not(None))
        .group_by(RequestAttempt.ai_provider_id)
        .subquery()
    )
    began = await read_dict(
        session,
        select(AiProvider.name, func.min(RequestAttempt.ended_at))
        .join(RequestAttempt, RequestAttempt.ai_provider_id == AiProvider.id)
        .outerjoin(good, good.c.ai_provider_id == AiProvider.id)
        .where(
            AiProvider.name.in_(failing),
            RequestAttempt.is_failed,
            SAYS_SOMETHING,
            or_(good.c.at.is_(None), RequestAttempt.ended_at > good.c.at),
        )
        .group_by(AiProvider.name),
    )
    return since | began
