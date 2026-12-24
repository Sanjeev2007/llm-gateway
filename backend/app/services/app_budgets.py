"""An app's budgets as admins set and see them. What a request does with them is in budgets.py."""
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.dashboard_errors import bad_request
from app.core.errors import PROVIDER_LABELS
from app.core.text import money_text
from app.models import Budget, BudgetMonth
from app.services.app_lookup import lock_app
from app.services.audit import add_audit_record
from app.services.budgets import has_no_budget
from app.services.top_ups import bring_budget_up_to_date, month_left, next_top_up_date, restart_stopped_budget

KEEP = object()  # in a change of budgets: the saved alert level stays (None there means no alert)


async def add_budgets(
    session: AsyncSession, app_id: int, amounts: dict[str, tuple[Decimal, Decimal | None]], today: date
) -> None:
    """Give an app a budget at each of these providers, with a first month starting today.

    `amounts` has the monthly amount and the alert level (None is no alert) by provider.
    """
    budgets = [
        Budget(app_id=app_id, company=provider, monthly_amount=monthly_amount, alert_amount=alert_amount)
        for provider, (monthly_amount, alert_amount) in amounts.items()
    ]
    session.add_all(budgets)
    await session.flush()  # gives the budgets their ids
    session.add_all(
        BudgetMonth(budget_id=budget.id, starts_on=today, added=budget.monthly_amount) for budget in budgets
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
    if starts_today and month.starts_on != today:  # a budget has one month per start date
        await restart_stopped_budget(session, budget=budget, current_month=month, today=today)
    elif not state.stopped:
        # Up to the new amount, not by the difference: raising it twice in a month can't add more. Never taken back.
        # A stopped budget's newest month is long over, and the request that restarts it brings the whole new amount.
        # Adding to that month too would give the money twice.
        month.added = max(month.added, monthly_amount)


async def set_budgets(
    session_factory: async_sessionmaker[AsyncSession],
    app_id: int,
    changes: dict[str, tuple],
    admin: str,
    now: datetime,
) -> dict[str, tuple[Decimal, Decimal | None]]:
    """Change an app's budgets at these providers, all of them or none. Gives what's saved for them now.

    `changes` is (monthly amount, alert level) by provider, as in add_budgets, but a monthly amount of None, or an
    alert level of KEEP, leaves the saved one as it is. So an old page can't undo another admin's change.
    """
    today = now.date()
    async with session_factory() as session, session.begin():
        await lock_app(session, app_id)
        budgets = (
            await session.scalars(
                select(Budget)
                .where(Budget.app_id == app_id, Budget.company.in_(changes))
                .order_by(Budget.id)
                .with_for_update()
            )
        ).all()
        # All their months at once and by id, like crash recovery. Budget by budget, the two could wait for each other.
        await session.execute(
            select(BudgetMonth.id)
            .where(BudgetMonth.budget_id.in_([budget.id for budget in budgets]))
            .order_by(BudgetMonth.id)
            .with_for_update()
        )
        old_amounts = {budget.company: (budget.monthly_amount, budget.alert_amount) for budget in budgets}

        for budget in budgets:
            monthly_amount, alert_amount = changes[budget.company]
            if alert_amount is not KEEP:
                budget.alert_amount = alert_amount
            if monthly_amount is not None and monthly_amount != budget.monthly_amount:
                await _change_monthly_amount(session, budget, monthly_amount, today)
        missing = {}
        for provider, (monthly_amount, alert_amount) in changes.items():
            if provider not in old_amounts:
                if monthly_amount is None:
                    raise bad_request("monthly_amount needed")
                missing[provider] = (monthly_amount, None if alert_amount is KEEP else alert_amount)
        await add_budgets(session, app_id, missing, today)
        saved = {budget.company: (budget.monthly_amount, budget.alert_amount) for budget in budgets} | missing

        _record_changes(session, app_id, changes, old_amounts, saved, admin, now)
    return {provider: saved[provider] for provider in changes}


def _record_changes(
    session: AsyncSession,
    app_id: int,
    changes: dict[str, tuple],
    old_amounts: dict[str, tuple[Decimal, Decimal | None]],
    saved: dict[str, tuple[Decimal, Decimal | None]],
    admin: str,
    now: datetime,
) -> None:
    """One audit record for each monthly amount and alert level that changed, in the order of `changes`."""
    actions = ("monthly amount changed", "alert level changed")
    for provider in changes:
        old = old_amounts.get(provider, (None, None))
        for what, old_value, new_value in zip(actions, old, saved[provider]):
            if new_value != old_value:
                add_audit_record(
                    session,
                    who=admin,
                    what=what,
                    when=now,
                    app_id=app_id,
                    company=provider,
                    old_value=_dollars(old_value),
                    new_value=_dollars(new_value),
                )


def _dollars(amount: Decimal | None) -> str | None:
    return None if amount is None else f"${money_text(amount)}"


async def describe_budgets(session: AsyncSession, app_id: int, today: date, deleted: bool) -> list[dict]:
    """The app's budgets as its page shows them. They must already be up to date.

    "left" is all the unspent money, so what's reserved is still in it. A request that was waiting at a top-up
    has its money held in the older month, which both numbers include.

    A month has "ended" when a newer one exists, when its next top-up date has come (a stopped or $0 budget
    gets no newer one), or when the app is `deleted`.
    """
    rows = await session.execute(
        select(Budget, BudgetMonth)
        .join(BudgetMonth, BudgetMonth.budget_id == Budget.id)
        .where(Budget.app_id == app_id)
        .order_by(BudgetMonth.starts_on.desc(), BudgetMonth.id.desc())
    )
    months_of: dict[Budget, list[BudgetMonth]] = {}
    for budget, month in rows:
        months_of.setdefault(budget, []).append(month)

    shown = []
    providers = list(PROVIDER_LABELS)
    for budget, months in sorted(months_of.items(), key=lambda item: providers.index(item[0].company)):
        current, *older = months
        held = sum(month.reserved for month in older)
        over = deleted or next_top_up_date(months[::-1]) <= today
        shown.append(
            {
                "provider": budget.company,
                "monthly_amount": money_text(budget.monthly_amount),
                "alert_amount": money_text(budget.alert_amount),
                "left": money_text(month_left(current) + held),
                "reserved": money_text(current.reserved + held),
                "months": [
                    {
                        "starts_on": month.starts_on,
                        "added": money_text(month.added),
                        "spent": money_text(month.spent),
                        "ended": over or month is not current,
                    }
                    for month in months
                ],
            }
        )
    return shown
