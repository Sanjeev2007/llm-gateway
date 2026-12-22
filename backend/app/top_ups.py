"""Monthly budget top-ups with carry-over (US-06a).

One function brings a budget up to date: requests, gateway startup and dashboard pages
all call bring_budget_up_to_date so there is no background scheduler and one rule everywhere.
"""
import asyncio
import calendar
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from itertools import pairwise

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.clock import Clock
from app.models import App, Budget, BudgetMonth

RETRY_SECONDS = 5.0


@dataclass(frozen=True)
class BudgetState:
    current_month: BudgetMonth | None
    months_added: int = 0


def month_left(month: BudgetMonth) -> Decimal:
    return month.carried_over + month.added - month.spent


def add_months(start: date, months: int, anchor_day: int | None = None) -> date:
    """Advance start by `months` calendar months, clamping the day to the target month's length."""
    total_months = (start.year * 12 + (start.month - 1)) + months
    year, month_zero = divmod(total_months, 12)
    month = month_zero + 1
    day = min(anchor_day if anchor_day is not None else start.day, calendar.monthrange(year, month)[1])
    return date(year, month, day)


def next_month_date(current: date, anchor_day: int) -> date:
    """One calendar month after current, returning to anchor_day after shorter months (e.g. 31 Jan -> 28 Feb -> 31 Mar)."""
    return add_months(current, 1, anchor_day=anchor_day)


def _anchor_day(months: list[BudgetMonth]) -> int:
    anchor_day = months[0].starts_on.day
    for prev, curr in pairwise(months):
        if curr.starts_on != next_month_date(prev.starts_on, anchor_day):
            anchor_day = curr.starts_on.day
    return anchor_day


async def bring_budget_up_to_date(session: AsyncSession, budget: Budget, today: date) -> BudgetState:
    """Add any missed monthly top-ups for one budget up to `today`.

    Caller must already hold SELECT ... FOR UPDATE on `budget`.
    """
    # Lock existing months in ascending id order to match settle_request and prevent deadlocks.
    locked_months = (
        await session.scalars(
            select(BudgetMonth)
            .where(BudgetMonth.budget_id == budget.id)
            .order_by(BudgetMonth.id.asc())
            .with_for_update()
        )
    ).all()
    if not locked_months:
        return BudgetState(current_month=None)

    months = sorted(locked_months, key=lambda m: (m.starts_on, m.id))
    latest = months[-1]
    anchor_day = _anchor_day(months)
    next_due = next_month_date(latest.starts_on, anchor_day)

    if next_due > today or budget.monthly_amount <= 0:
        return BudgetState(current_month=latest)

    is_deleted = await session.scalar(select(App.deleted).where(App.id == budget.app_id))
    if is_deleted:
        return BudgetState(current_month=latest)

    added_count = 0
    while next_due <= today:
        new_month = BudgetMonth(
            budget_id=budget.id,
            starts_on=next_due,
            carried_over=month_left(latest) - latest.reserved,
            added=budget.monthly_amount,
            spent=Decimal(0),
            reserved=Decimal(0),
            alert_sent=False,
        )
        session.add(new_month)
        await session.flush()
        latest = new_month
        added_count += 1
        next_due = next_month_date(latest.starts_on, anchor_day)

    return BudgetState(current_month=latest, months_added=added_count)


async def bring_all_budgets_up_to_date(
    session_factory: async_sessionmaker[AsyncSession],
    today: date,
) -> int:
    """Bring every active budget up to date on startup, locking in budget id order to avoid deadlocks."""
    added_count = 0
    async with session_factory() as session, session.begin():
        budgets = (
            await session.scalars(
                select(Budget)
                .join(App, App.id == Budget.app_id)
                .where(App.deleted.is_(False), Budget.monthly_amount > 0)
                .order_by(Budget.id.asc())
                .with_for_update(of=Budget)
            )
        ).all()
        for budget in budgets:
            state = await bring_budget_up_to_date(session, budget, today)
            added_count += state.months_added
    return added_count


async def bring_all_budgets_up_to_date_once_possible(
    session_factory: async_sessionmaker[AsyncSession],
    clock: Clock,
) -> None:
    """Keep trying until the database is back when the gateway started with the database down."""
    while True:
        await asyncio.sleep(RETRY_SECONDS)
        try:
            added = await bring_all_budgets_up_to_date(session_factory, clock.today())
        except Exception:  # noqa: BLE001, S112 - database still down, startup already warned
            continue
        if added:
            print(f"The database is back: added {added} budget month(s).", flush=True)
        return
