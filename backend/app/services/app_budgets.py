"""An app's budgets as admins set and see them. What a request does with them is in budgets.py."""
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.clock import day_start
from app.core.dashboard_errors import bad_request
from app.core.errors import PROVIDER_LABELS
from app.core.text import money_text
from app.models import AiProvider, Budget, BudgetMonth, provider_id
from app.services.app_lookup import lock_app
from app.services.audit import add_audit_record
from app.services.budgets import has_no_budget
from app.services.top_ups import (
    bring_budget_up_to_date,
    month_left,
    next_top_up_date,
    restart_stopped_budget,
)

KEEP = object()  # in a change of budgets: the saved alert level stays (None there means no alert)


async def add_budgets(
    session: AsyncSession, app_id: int, amounts: dict[str, tuple[Decimal, Decimal | None]], now: datetime
) -> None:
    """Give an app a budget at each of these providers, with a first month starting today.

    `amounts` has the monthly amount and the alert level (None is no alert) by provider.
    """
    budgets = [
        Budget(
            app_id=app_id,
            ai_provider_id=provider_id(provider),
            monthly_amount=monthly_amount,
            alert_below_amount=alert_amount,
            created_at=now,
        )
        for provider, (monthly_amount, alert_amount) in amounts.items()
    ]
    session.add_all(budgets)
    await session.flush()  # gives the budgets their ids
    today = now.date()
    session.add_all(
        BudgetMonth(
            budget_id=budget.id,
            month_starts_on=today,
            added_amount=budget.monthly_amount,
            created_at=day_start(today),
        )
        for budget in budgets
    )


async def _change_monthly_amount(session: AsyncSession, budget: Budget, monthly_amount: Decimal, today: date) -> None:
    """Use another monthly amount. A higher one counts right away, a lower one from the next top-up on.

    A budget that counts as none starts today, like a new one. Caller must have locked `budget`.
    """
    # Top-ups that were already due still get the old amount.
    state = await bring_budget_up_to_date(session, budget, today, app_deleted=False)
    starts_today = has_no_budget(budget, state.current_month)
    if budget.monthly_amount <= 0 and not starts_today:
        state = await bring_budget_up_to_date(session, budget, today, app_deleted=False, add_zero_months=True)
    month = state.current_month

    budget.monthly_amount = monthly_amount
    if starts_today and month.month_starts_on != today:  # a budget has one month per start date
        await restart_stopped_budget(session, budget=budget, current_month=month, today=today)
    elif not state.stopped:
        # Up to the new amount, not by the difference: raising it twice in a month can't add more. Never taken back.
        # A stopped budget's newest month is long over, and the request that restarts it brings the whole new amount.
        # Adding to that month too would give the money twice.
        month.added_amount = max(month.added_amount, monthly_amount)


async def set_budgets(
    session_factory: async_sessionmaker[AsyncSession],
    app_id: int,
    changes: dict[str, tuple],
    admin_id: int,
    now: datetime,
) -> dict[str, tuple[Decimal, Decimal | None]]:
    """Change an app's budgets at these providers, all of them or none. Gives what's saved for them now.

    `changes` is (monthly amount, alert level) by provider, as in add_budgets, but a monthly amount of None, or an
    alert level of KEEP, leaves the saved one as it is. So an old page can't undo another admin's change.
    """
    today = now.date()
    async with session_factory() as session, session.begin():
        await lock_app(session, app_id)
        rows = await session.execute(
            select(AiProvider.name, Budget)
            .join(Budget, Budget.ai_provider_id == AiProvider.id)
            .where(Budget.app_id == app_id, AiProvider.name.in_(changes))
            .order_by(Budget.id)
            .with_for_update(of=Budget)
        )
        budgets = dict(rows.all())  # by provider
        # All their months at once and by id, like crash recovery. Budget by budget, the two could wait for each other.
        await session.execute(
            select(BudgetMonth.id)
            .where(BudgetMonth.budget_id.in_([budget.id for budget in budgets.values()]))
            .order_by(BudgetMonth.id)
            .with_for_update()
        )
        old_amounts = _amounts_of(budgets)

        for provider, budget in budgets.items():
            monthly_amount, alert_amount = changes[provider]
            if alert_amount is not KEEP:
                budget.alert_below_amount = alert_amount
            if monthly_amount is not None and monthly_amount != budget.monthly_amount:
                await _change_monthly_amount(session, budget, monthly_amount, today)
        missing = {}
        for provider, (monthly_amount, alert_amount) in changes.items():
            if provider not in budgets:
                if monthly_amount is None:
                    raise bad_request("monthly_amount needed")
                missing[provider] = (monthly_amount, None if alert_amount is KEEP else alert_amount)
        await add_budgets(session, app_id, missing, now)
        saved = _amounts_of(budgets) | missing

        _record_changes(session, app_id, changes, old_amounts, saved, admin_id, now)
    return {provider: saved[provider] for provider in changes}


def _amounts_of(budgets: dict[str, Budget]) -> dict[str, tuple[Decimal, Decimal | None]]:
    return {provider: (budget.monthly_amount, budget.alert_below_amount) for provider, budget in budgets.items()}


def _record_changes(
    session: AsyncSession,
    app_id: int,
    changes: dict[str, tuple],
    old_amounts: dict[str, tuple[Decimal, Decimal | None]],
    saved: dict[str, tuple[Decimal, Decimal | None]],
    admin_id: int,
    now: datetime,
) -> None:
    """One audit record for each monthly amount and alert level that changed, in the order of `changes`."""
    actions = ("monthly_amount_changed", "alert_level_changed")
    for provider in changes:
        old = old_amounts.get(provider, (None, None))
        for action, old_value, new_value in zip(actions, old, saved[provider]):
            if new_value != old_value:
                add_audit_record(
                    session,
                    done_by_id=admin_id,
                    action=action,
                    when=now,
                    app_id=app_id,
                    ai_provider_id=provider_id(provider),
                    old_value=_dollars(old_value),
                    new_value=_dollars(new_value),
                )


def _dollars(amount: Decimal | None) -> str | None:
    return None if amount is None else f"${money_text(amount)}"


def describe_amounts(provider: str, monthly_amount: Decimal, alert_amount: Decimal | None) -> dict:
    """A budget's two amounts as the dashboard reads them."""
    return {
        "provider": provider,
        "monthly_amount": money_text(monthly_amount),
        "alert_amount": money_text(alert_amount),
    }


def money_now(months: list, today: date, deleted: bool = False) -> tuple[Decimal, Decimal, bool]:
    """A budget's "left" and "reserved", and whether its newest month is over. `months` is all of them, oldest first.

    "left" is all the unspent money, so what's reserved is still in it. A request that was waiting at a top-up
    has its money held in the older month, which both numbers include.

    The newest month is over when its next top-up date has come (a stopped or $0 budget gets no newer one), or
    when the app is `deleted`.
    """
    *older, current = months
    held = sum(month.reserved_amount for month in older)
    over = deleted or next_top_up_date(months) <= today
    return month_left(current) + held, current.reserved_amount + held, over


async def describe_budgets(
    session: AsyncSession, app_id: int, today: date, deleted: bool, in_warning: set[int]
) -> list[dict]:
    """The app's budgets as its page shows them. They must already be up to date.

    A month has "ended" when a newer one exists, or when it's the newest and is over. `in_warning` is the ids of
    the budgets that have an alert.
    """
    rows = await session.execute(
        select(AiProvider.name, Budget, BudgetMonth)
        .join(Budget, Budget.ai_provider_id == AiProvider.id)
        .join(BudgetMonth, BudgetMonth.budget_id == Budget.id)
        .where(Budget.app_id == app_id)
        .order_by(BudgetMonth.month_starts_on.desc(), BudgetMonth.id.desc())
    )
    budgets: dict[str, Budget] = {}
    months_of: dict[str, list[BudgetMonth]] = {}
    for provider, budget, month in rows:
        budgets[provider] = budget
        months_of.setdefault(provider, []).append(month)

    shown = []
    for provider in sorted(budgets, key=list(PROVIDER_LABELS).index):
        budget, months = budgets[provider], months_of[provider]
        current = months[0]  # newest first
        left, reserved, over = money_now(months[::-1], today, deleted)
        shown.append(
            describe_amounts(provider, budget.monthly_amount, budget.alert_below_amount)
            | {
                "left": money_text(left),
                "reserved": money_text(reserved),
                "in_warning": budget.id in in_warning,
                "months": [
                    {
                        "starts_on": month.month_starts_on,
                        "added": money_text(month.added_amount),
                        "spent": money_text(month.spent_amount),
                        "ended": over or month is not current,
                    }
                    for month in months
                ],
            }
        )
    return shown
