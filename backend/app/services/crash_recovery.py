"""Crash recovery on startup: fail unfinished requests and release their reserved money (US-06c)."""
from collections import defaultdict
from datetime import datetime
from decimal import Decimal

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.models import Request, RequestAttempt
from app.services.budgets import settle_request

CRASH_REASON = "gateway crashed"
RETRY_SECONDS = 5.0


async def recover_crashed_requests(
    session_factory: async_sessionmaker[AsyncSession],
    *,
    recovered_at: datetime,
    started_before: datetime | None = None,
) -> int:
    """Mark leftover 'started' requests failed and release their reserved money, all in one step."""
    async with session_factory() as session, session.begin():
        query = select(Request).where(Request.status == "started")
        if started_before is not None:
            query = query.where(Request.created_at < started_before)
        crashed = (await session.scalars(query.order_by(Request.id).with_for_update())).all()
        if not crashed:
            return 0

        crashed_ids = [req.id for req in crashed]
        for req in crashed:
            req.status = "failed"
            req.status_reason = CRASH_REASON

        # Unfinished attempts stay with empty tokens and cost (unknown, not zero).
        await session.execute(
            update(RequestAttempt)
            .where(RequestAttempt.request_id.in_(crashed_ids), RequestAttempt.ended_at.is_(None))
            .values(
                ended_at=recovered_at,
                is_failed=True,
                error_message=CRASH_REASON,
                input_tokens=None,
                output_tokens=None,
                real_cost=None,
                demo_cost=None,
            )
        )

        # Sum by budget_month_id so many crashed requests in one month update it once, in id order.
        totals_by_month: dict[int, Decimal] = defaultdict(Decimal)
        for req in crashed:
            if req.budget_month_id is not None and req.reserved_amount is not None:
                totals_by_month[req.budget_month_id] += req.reserved_amount
        for budget_month_id, total_reserved in sorted(totals_by_month.items()):
            await settle_request(
                session,
                budget_month_id=budget_month_id,
                reserved_amount=total_reserved,
                cost=Decimal(0),
            )
        return len(crashed)
