"""What's wrong right now (US-20). Worked out each time, never saved, so an alert leaves by itself once it's fixed."""
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from sqlalchemy import func, or_, select
from sqlalchemy.dialects.postgresql import distinct_on
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.text import money_text
from app.models import AiProvider, App, Budget, BudgetMonth
from app.services.budgets import has_no_budget
from app.services.top_ups import bring_due_budgets_up_to_date, month_left

SHOWN = 50
# The id of each budget's newest month.
NEWEST_MONTHS = (
    select(BudgetMonth.id)
    .ext(distinct_on(BudgetMonth.budget_id))
    .order_by(BudgetMonth.budget_id, BudgetMonth.month_starts_on.desc(), BudgetMonth.id.desc())
)


@dataclass(frozen=True)
class BudgetWarning:
    """A budget whose top-ups have stopped, or else one that's low. `month` is its newest one."""

    app_id: int
    app_name: str
    provider: str
    alert_amount: Decimal | None
    month: BudgetMonth
    left: Decimal
    is_stopped: bool


async def budgets_in_warning(
    session_factory: async_sessionmaker[AsyncSession], today: date, app_ids: list[int] | None = None
) -> list[BudgetWarning]:
    """Every budget in warning, of these apps (None: every app), by the app's name. Deleted apps have none.

    Low is: what's left, as the app's page shows it, is at or below the alert amount. Budgets that are due get their
    top-up first, so one that only waits for its new month isn't low. A stopped one isn't called low either: a higher
    amount adds nothing to it, and the first request that its money can't cover brings the whole monthly amount.
    """
    stopped = await bring_due_budgets_up_to_date(session_factory, today, app_ids)
    # A request that was waiting at a top-up has its money held in an older month. That isn't spent, so it's left.
    reserved = (
        select(BudgetMonth.budget_id, func.sum(BudgetMonth.reserved_amount).label("amount"))
        .where(BudgetMonth.reserved_amount != 0)
        .group_by(BudgetMonth.budget_id)
        .subquery()
    )
    left = month_left(BudgetMonth) + func.coalesce(reserved.c.amount, 0) - BudgetMonth.reserved_amount
    is_low = left <= Budget.alert_below_amount  # never without an alert amount
    query = (
        select(App.id, App.name, AiProvider.name, Budget, BudgetMonth, left)
        .join(Budget, Budget.app_id == App.id)
        .join(AiProvider, AiProvider.id == Budget.ai_provider_id)
        .join(BudgetMonth, BudgetMonth.budget_id == Budget.id)
        .outerjoin(reserved, reserved.c.budget_id == Budget.id)
        .where(App.is_deleted.is_(False), BudgetMonth.id.in_(NEWEST_MONTHS), or_(is_low, Budget.id.in_(stopped)))
        .where(*([] if app_ids is None else [App.id.in_(app_ids)]))
        .order_by(func.lower(App.name), AiProvider.name)
    )
    async with session_factory() as session:
        rows = (await session.execute(query)).all()
    return [
        BudgetWarning(app_id, app_name, provider, budget.alert_below_amount, month, left, budget.id in stopped)
        for app_id, app_name, provider, budget, month, left in rows
        if not has_no_budget(budget, month)
    ]


def _budget_alert(kind: str, warning: BudgetWarning, **amounts: str) -> dict:
    return {
        "key": f"{kind}:{warning.app_id}:{warning.provider}",
        "kind": kind,
        "app": {"id": warning.app_id, "name": warning.app_name},
        "provider": warning.provider,
        **amounts,
    }


def _budget_alerts(warnings: list[BudgetWarning]) -> list[dict]:
    """Low ones first: an app that's used can soon be refused, while stopped top-ups are about an unused one."""
    low = [
        _budget_alert(
            "low_budget", warning, left=money_text(warning.left), alert_amount=money_text(warning.alert_amount)
        )
        for warning in warnings
        if not warning.is_stopped
    ]
    return low + [_budget_alert("top_ups_stopped", warning) for warning in warnings if warning.is_stopped]


async def list_alerts(session_factory: async_sessionmaker[AsyncSession], today: date) -> dict:
    """The first 50 alerts, and how many more there are."""
    alerts = _budget_alerts(await budgets_in_warning(session_factory, today))
    return {"alerts": alerts[:SHOWN], "more": max(0, len(alerts) - SHOWN)}
