"""Crash recovery on startup: fail unfinished requests and release their reserved money (US-06c)."""
from datetime import datetime
from decimal import Decimal

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.models import Budget, BudgetMonth, Request, RequestAttempt
from app.services.budgets import Reservation, lock_budgets_where, settle_request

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

        for req in crashed:
            req.status = "failed"
            req.status_reason = CRASH_REASON

        # Each unfinished try still holds its money. The budgets are locked first, as requests do: a month that's
        # changed twice in here (its own money, and what an older month carries over) makes PostgreSQL lock its budget.
        unfinished = RequestAttempt.request_id.in_([req.id for req in crashed]), RequestAttempt.ended_at.is_(None)
        holding = (
            select(BudgetMonth.budget_id)
            .join(RequestAttempt, RequestAttempt.budget_month_id == BudgetMonth.id)
            .where(*unfinished)
        )
        await lock_budgets_where(session, Budget.id.in_(holding))
        # Added up by month, so that a month with many is updated once.
        held = await session.execute(
            select(RequestAttempt.budget_month_id, func.sum(RequestAttempt.reserved_amount))
            .where(*unfinished, RequestAttempt.budget_month_id.is_not(None))
            .group_by(RequestAttempt.budget_month_id)
            .order_by(RequestAttempt.budget_month_id)
        )
        for budget_month_id, reserved_amount in held.all():
            await settle_request(session, Reservation(budget_month_id, reserved_amount), cost=Decimal(0))

        # Unfinished attempts stay with empty tokens and cost (unknown, not zero).
        await session.execute(
            update(RequestAttempt)
            .where(*unfinished)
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
        return len(crashed)
