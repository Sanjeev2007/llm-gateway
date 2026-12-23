"""Monthly budget top-ups with carry-over, 3-month stop and restart (US-06a).

One function brings a budget up to date: requests, gateway startup and dashboard pages
all call bring_budget_up_to_date so there is no background scheduler and one rule everywhere.
"""
import calendar
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from itertools import pairwise

from sqlalchemy import func, literal_column, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.models import App, Budget, BudgetMonth, Request

UNUSED_MONTHS_BEFORE_STOP = 3


@dataclass(frozen=True)
class BudgetState:
    current_month: BudgetMonth | None
    stopped: bool = False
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


def _active_cycle(months: list[BudgetMonth]) -> tuple[int, date]:
    """Return (anchor_day, cycle_start) for the current active top-up cycle.

    A month whose start date breaks the expected monthly cadence marks a restart,
    which resets both the anchor day and the start of the active cycle.
    """
    anchor_day = months[0].starts_on.day
    cycle_start = months[0].starts_on
    for prev, curr in pairwise(months):
        if curr.starts_on != next_month_date(prev.starts_on, anchor_day):
            anchor_day = curr.starts_on.day
            cycle_start = curr.starts_on
    return anchor_day, cycle_start


async def _last_used_before(session: AsyncSession, month_ids: list[int], before: date) -> date | None:
    """Latest local date a request passed the budget check for this budget strictly before `before`."""
    cutoff = datetime(before.year, before.month, before.day).astimezone()
    last_sent = await session.scalar(
        select(func.max(Request.sent_at)).where(
            Request.budget_month_id.in_(month_ids),
            Request.sent_at < cutoff,
        )
    )
    return last_sent.astimezone().date() if last_sent is not None else None


async def _append_month(
    session: AsyncSession,
    *,
    budget: Budget,
    previous: BudgetMonth,
    starts_on: date,
) -> BudgetMonth:
    new_month = BudgetMonth(
        budget_id=budget.id,
        starts_on=starts_on,
        carried_over=month_left(previous) - previous.reserved,
        added=budget.monthly_amount,
        spent=Decimal(0),
        reserved=Decimal(0),
        alert_sent=False,
    )
    session.add(new_month)
    await session.flush()
    return new_month


async def restart_stopped_budget(
    session: AsyncSession,
    *,
    budget: Budget,
    current_month: BudgetMonth,
    today: date,
) -> BudgetMonth:
    """Start a stopped or empty $0 budget again today with its monthly amount, carrying over only free money."""
    return await _append_month(session, budget=budget, previous=current_month, starts_on=today)


async def bring_budget_up_to_date(
    session: AsyncSession,
    budget: Budget,
    today: date,
    *,
    app_deleted: bool | None = None,
    add_zero_months: bool = False,
) -> BudgetState:
    """Add any missed monthly top-ups for one budget up to `today`, stopping after 3 unused months.

    Caller must already hold SELECT ... FOR UPDATE on `budget`.
    "Stopped" is derived rather than stored: a top-up date passed with 3 months of no passed
    requests before it, so no new month was added.

    A $0 budget gets no months, unless `add_zero_months` asks for the missed ones, with $0 added. That's for
    just before its amount changes: otherwise the new amount would be added for those dates too.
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
    anchor_day, cycle_start = _active_cycle(months)
    next_due = next_month_date(latest.starts_on, anchor_day)

    if next_due > today or (budget.monthly_amount <= 0 and not add_zero_months):
        return BudgetState(current_month=latest)

    is_deleted = (
        app_deleted
        if app_deleted is not None
        else await session.scalar(select(App.deleted).where(App.id == budget.app_id))
    )
    if is_deleted:
        return BudgetState(current_month=latest)

    # Only requests strictly before the due date count, so spending remaining money after a stop
    # cannot retroactively un-stop the budget.
    last_used = await _last_used_before(session, [m.id for m in months], next_due)
    last_activity = max(last_used, cycle_start) if last_used is not None else cycle_start
    stop_on = add_months(last_activity, UNUSED_MONTHS_BEFORE_STOP)
    if budget.monthly_amount <= 0 and next_due < stop_on:
        # It hadn't stopped yet when its dates began to pass without months. Requests after the first of those
        # dates aren't in last_used, so it can't say that a later one stopped it.
        stop_on = date.max

    added_count = 0
    while next_due <= today:
        if next_due >= stop_on:
            return BudgetState(current_month=latest, stopped=True, months_added=added_count)
        latest = await _append_month(session, budget=budget, previous=latest, starts_on=next_due)
        added_count += 1
        next_due = next_month_date(latest.starts_on, anchor_day)

    return BudgetState(current_month=latest, months_added=added_count)


async def bring_all_budgets_up_to_date(
    session_factory: async_sessionmaker[AsyncSession],
    today: date,
) -> int:
    """Bring every active budget up to date on startup, one short transaction per budget."""
    async with session_factory() as session:
        budget_ids = (
            await session.scalars(
                select(Budget.id)
                .join(App, App.id == Budget.app_id)
                .where(App.deleted.is_(False), Budget.monthly_amount > 0)
                .order_by(Budget.id.asc())
            )
        ).all()
    return await _bring_up_to_date(session_factory, budget_ids, today)


async def bring_due_budgets_up_to_date(
    session_factory: async_sessionmaker[AsyncSession], today: date, app_id: int | None = None
) -> int:
    """For the dashboard's pages: only the budgets that may get a month are touched, of one app or of every app.

    Normally there are none, and it costs one query. For every app, budgets that have stopped are left out too:
    their top-up date has passed, but there is nothing to add. One app's few are simply all looked at.
    """
    newest = (
        select(
            BudgetMonth.budget_id,
            func.max(BudgetMonth.starts_on).label("starts_on"),
            func.count().label("months"),
        )
        .group_by(BudgetMonth.budget_id)
        .subquery()
    )
    # One that was never used stops after its 3rd month. One that was used has stopped unless a request passed
    # after the day 2 months before its newest month began.
    used_lately = (
        select(Request.request_id)
        .join(BudgetMonth, BudgetMonth.id == Request.budget_month_id)
        .where(
            BudgetMonth.budget_id == Budget.id,
            Request.sent_at >= newest.c.starts_on - literal_column("interval '2 months -1 day'"),
        )
        .exists()
    )
    may_not_have_stopped = (newest.c.months < UNUSED_MONTHS_BEFORE_STOP) | used_lately
    async with session_factory() as session:
        budget_ids = (
            await session.scalars(
                select(Budget.id)
                .join(App, App.id == Budget.app_id)
                .join(newest, newest.c.budget_id == Budget.id)
                .where(
                    App.deleted.is_(False),
                    Budget.monthly_amount > 0,
                    newest.c.starts_on + literal_column("interval '1 month'") <= today,
                    may_not_have_stopped if app_id is None else Budget.app_id == app_id,
                )
                .order_by(Budget.id.asc())
            )
        ).all()
    return await _bring_up_to_date(session_factory, budget_ids, today)


async def _bring_up_to_date(
    session_factory: async_sessionmaker[AsyncSession], budget_ids: list[int], today: date
) -> int:
    """Bring these budgets up to date, one short transaction each. Gives how many months were added."""
    added_count = 0
    for budget_id in budget_ids:
        async with session_factory() as session, session.begin():
            budget = await session.scalar(
                select(Budget)
                .join(App, App.id == Budget.app_id)
                .where(Budget.id == budget_id, App.deleted.is_(False), Budget.monthly_amount > 0)
                .with_for_update(of=Budget)
            )
            if budget is None:
                continue
            state = await bring_budget_up_to_date(session, budget, today, app_deleted=False)
            added_count += state.months_added
    return added_count
