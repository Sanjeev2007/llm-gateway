"""Monthly budget top-ups with carry-over, 3-month stop and restart (US-06a).

One function brings a budget up to date: requests, gateway startup and dashboard pages
all call bring_budget_up_to_date so there is no background scheduler and one rule everywhere.
"""
import calendar
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from itertools import groupby, pairwise

from sqlalchemy import and_, func, literal_column, or_, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.clock import day_start
from app.models import App, Budget, BudgetMonth, Request, RequestAttempt

UNUSED_MONTHS_BEFORE_STOP = 3
# The budgets that get top-ups. A query with this has to join App.
GETS_TOP_UPS = and_(App.is_deleted.is_(False), Budget.monthly_amount > 0)


@dataclass(frozen=True)
class BudgetState:
    current_month: BudgetMonth | None
    stopped: bool = False
    months_added: int = 0


def month_left(month: BudgetMonth) -> Decimal:
    return month.carried_over_amount + month.added_amount - month.spent_amount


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
    A $0 budget that gets an amount on the exact date its next month would have started doesn't break it, so it
    keeps its old top-up day (31 Jan, set on 28 Feb: next on 31 March, not 28 March).
    """
    anchor_day = months[0].month_starts_on.day
    cycle_start = months[0].month_starts_on
    for prev, curr in pairwise(months):
        if curr.month_starts_on != next_month_date(prev.month_starts_on, anchor_day):
            anchor_day = curr.month_starts_on.day
            cycle_start = curr.month_starts_on
    return anchor_day, cycle_start


def next_top_up_date(months: list[BudgetMonth]) -> date:
    """When the newest of a budget's months is over. `months` is all of them, oldest first."""
    anchor_day, _ = _active_cycle(months)
    return next_month_date(months[-1].month_starts_on, anchor_day)


def _stops_on(cycle_start: date, last_sent: datetime | None) -> date:
    """A top-up date from this day on adds nothing. `last_sent` is the last use before the first missed date."""
    last_activity = cycle_start
    if last_sent is not None:
        last_activity = max(last_sent.astimezone().date(), cycle_start)
    return add_months(last_activity, UNUSED_MONTHS_BEFORE_STOP)


async def _last_used_before(session: AsyncSession, month_ids: list[int], before: date) -> datetime | None:
    """When the last request arrived that this budget held money for, before the day `before`."""
    return await session.scalar(
        select(func.max(Request.created_at))
        .join(RequestAttempt, RequestAttempt.request_id == Request.id)
        .where(RequestAttempt.budget_month_id.in_(month_ids), Request.created_at < day_start(before))
    )


async def _append_month(
    session: AsyncSession,
    *,
    budget: Budget,
    previous: BudgetMonth,
    starts_on: date,
) -> BudgetMonth:
    # Still at or below the alert amount with the new money: that's the same drop, so its email isn't sent again.
    alert_amount = budget.alert_below_amount
    is_still_low = alert_amount is not None and month_left(previous) + budget.monthly_amount <= alert_amount
    new_month = BudgetMonth(
        budget_id=budget.id,
        month_starts_on=starts_on,
        carried_over_amount=month_left(previous) - previous.reserved_amount,
        added_amount=budget.monthly_amount,
        spent_amount=Decimal(0),
        reserved_amount=Decimal(0),
        is_alert_sent=previous.is_alert_sent and is_still_low,
        created_at=day_start(starts_on),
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

    months = sorted(locked_months, key=lambda m: (m.month_starts_on, m.id))
    latest = months[-1]
    anchor_day, cycle_start = _active_cycle(months)
    next_due = next_month_date(latest.month_starts_on, anchor_day)

    if next_due > today or (budget.monthly_amount <= 0 and not add_zero_months):
        return BudgetState(current_month=latest)

    is_deleted = (
        app_deleted
        if app_deleted is not None
        else await session.scalar(select(App.is_deleted).where(App.id == budget.app_id))
    )
    if is_deleted:
        return BudgetState(current_month=latest)

    # Only requests strictly before the due date count, so spending remaining money after a stop
    # cannot retroactively un-stop the budget.
    stop_on = _stops_on(cycle_start, await _last_used_before(session, [m.id for m in months], next_due))
    if budget.monthly_amount <= 0 and next_due < stop_on:
        # It hadn't stopped yet when its dates began to pass without months. Requests after the first of those
        # dates don't count towards stop_on, so it can't say that a later one stopped it.
        stop_on = date.max

    added_count = 0
    while next_due <= today:
        if next_due >= stop_on:
            return BudgetState(current_month=latest, stopped=True, months_added=added_count)
        latest = await _append_month(session, budget=budget, previous=latest, starts_on=next_due)
        added_count += 1
        next_due = next_month_date(latest.month_starts_on, anchor_day)

    return BudgetState(current_month=latest, months_added=added_count)


async def bring_all_budgets_up_to_date(
    session_factory: async_sessionmaker[AsyncSession],
    today: date,
) -> None:
    """Bring every active budget up to date on startup, one short transaction per budget."""
    async with session_factory() as session:
        budget_ids = (
            await session.scalars(
                select(Budget.id)
                .join(App, App.id == Budget.app_id)
                .where(GETS_TOP_UPS)
                .order_by(Budget.id.asc())
            )
        ).all()
    await _bring_up_to_date(session_factory, budget_ids, today)


async def bring_due_budgets_up_to_date(
    session_factory: async_sessionmaker[AsyncSession], today: date, app_ids: list[int] | None = None
) -> set[int]:
    """For the dashboard's pages, of the apps they show (None: every app): only budgets that get a month are locked.
    Gives the budgets whose top-ups have stopped.

    Normally no budget gets one, and finding that out takes one query, or two when some budgets have stopped.
    """
    async with session_factory() as session:
        due, stopped = await _find_due_budgets(session, today, app_ids)
    return stopped | await _bring_up_to_date(session_factory, due, today)


async def _find_due_budgets(
    session: AsyncSession, today: date, app_ids: list[int] | None = None
) -> tuple[list[int], set[int]]:
    """The budgets that would get a month today, and those that have stopped, by the same rule as
    bring_budget_up_to_date, in two queries.

    That's as it runs for a request or a page, without add_zero_months: a $0 budget gets nothing then.
    """
    # A top-up date is never sooner than one calendar month after the newest month began.
    a_month_old = (
        select(BudgetMonth.budget_id)
        .group_by(BudgetMonth.budget_id)
        .having(func.max(BudgetMonth.month_starts_on) + literal_column("interval '1 month'") <= today)
    )
    # Only the two columns: that's several times faster than whole rows once many budgets have stopped.
    months = await session.execute(
        select(BudgetMonth.budget_id, BudgetMonth.month_starts_on)
        .join(Budget, Budget.id == BudgetMonth.budget_id)
        .join(App, App.id == Budget.app_id)
        .where(GETS_TOP_UPS, BudgetMonth.budget_id.in_(a_month_old))
        .where(*([] if app_ids is None else [Budget.app_id.in_(app_ids)]))
        .order_by(BudgetMonth.budget_id, BudgetMonth.month_starts_on, BudgetMonth.id)
    )
    missed = {}  # budget id: (its first top-up date without a month, the start of its cycle)
    for budget_id, its_months in groupby(months, key=lambda month: month.budget_id):
        its_months = list(its_months)
        anchor_day, cycle_start = _active_cycle(its_months)
        next_due = next_month_date(its_months[-1].month_starts_on, anchor_day)
        if next_due <= today:
            missed[budget_id] = next_due, cycle_start
    if not missed:
        return [], set()

    # _last_used_before, for all of them at once. By date, because many share one: a condition per budget is slow.
    missed_on = defaultdict(list)
    for budget_id, (next_due, _) in missed.items():
        missed_on[next_due].append(budget_id)
    before_its_date = [
        and_(BudgetMonth.budget_id.in_(budget_ids), Request.created_at < day_start(next_due))
        for next_due, budget_ids in missed_on.items()
    ]
    rows = await session.execute(
        select(BudgetMonth.budget_id, func.max(Request.created_at))
        .join(RequestAttempt, RequestAttempt.budget_month_id == BudgetMonth.id)
        .join(Request, Request.id == RequestAttempt.request_id)
        .where(or_(*before_its_date))
        .group_by(BudgetMonth.budget_id)
    )
    last_sent = dict(rows.all())
    due = [
        budget_id
        for budget_id, (next_due, cycle_start) in missed.items()
        if next_due < _stops_on(cycle_start, last_sent.get(budget_id))
    ]
    return due, missed.keys() - due


async def _bring_up_to_date(
    session_factory: async_sessionmaker[AsyncSession], budget_ids: list[int], today: date
) -> set[int]:
    """Bring these budgets up to date, one short transaction each. Gives those that have stopped."""
    stopped = set()
    for budget_id in budget_ids:
        async with session_factory() as session, session.begin():
            budget = await session.scalar(
                select(Budget)
                .join(App, App.id == Budget.app_id)
                .where(Budget.id == budget_id, GETS_TOP_UPS)
                .with_for_update(of=Budget)
            )
            if budget is None:
                continue
            state = await bring_budget_up_to_date(session, budget, today, app_deleted=False)
            if state.stopped:
                stopped.add(budget_id)
    return stopped
