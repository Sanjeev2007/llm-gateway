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


@dataclass(frozen=True)
class BudgetWarning:
    """A budget that's low, or whose top-ups have stopped, or both. `month` is its newest one."""

    app_id: int
    app_name: str
    provider: str
    alert_amount: Decimal | None
    month: BudgetMonth
    left: Decimal
    is_low: bool
    is_stopped: bool


async def budgets_in_warning(
    session_factory: async_sessionmaker[AsyncSession], today: date, app_ids: list[int] | None = None
) -> list[BudgetWarning]:
    """Every budget in warning, of these apps (None: every app), by the app's name. Deleted apps have none.

    Low is: what's left, as the app's page shows it, is at or below the alert amount. Budgets that are due get their
    top-up first, so one that only waits for its new month isn't low.
    """
    stopped = await bring_due_budgets_up_to_date(session_factory, today, app_ids)
    # A request that was waiting at a top-up has its money held in an older month. That isn't spent, so it's left.
    held = func.sum(BudgetMonth.reserved_amount).over(partition_by=BudgetMonth.budget_id) - BudgetMonth.reserved_amount
    newest = (
        select(BudgetMonth.id, (month_left(BudgetMonth) + held).label("left"))
        .ext(distinct_on(BudgetMonth.budget_id))
        .order_by(BudgetMonth.budget_id, BudgetMonth.month_starts_on.desc(), BudgetMonth.id.desc())
        .subquery()
    )
    is_low = func.coalesce(newest.c.left <= Budget.alert_below_amount, False)  # no alert amount: never low
    query = (
        select(App.id, App.name, AiProvider.name, Budget, BudgetMonth, newest.c.left, is_low)
        .join(BudgetMonth, BudgetMonth.id == newest.c.id)
        .join(Budget, Budget.id == BudgetMonth.budget_id)
        .join(App, App.id == Budget.app_id)
        .join(AiProvider, AiProvider.id == Budget.ai_provider_id)
        .where(App.is_deleted.is_(False), or_(is_low, Budget.id.in_(stopped)))
        .where(*([] if app_ids is None else [App.id.in_(app_ids)]))
        .order_by(func.lower(App.name), AiProvider.name)
    )
    async with session_factory() as session:
        rows = (await session.execute(query)).all()
    return [
        BudgetWarning(app_id, app_name, provider, budget.alert_below_amount, month, left, low, budget.id in stopped)
        for app_id, app_name, provider, budget, month, left, low in rows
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
        if warning.is_low
    ]
    return low + [_budget_alert("top_ups_stopped", warning) for warning in warnings if warning.is_stopped]


async def list_alerts(session_factory: async_sessionmaker[AsyncSession], today: date) -> dict:
    """The first 50 alerts, and how many more there are."""
    alerts = _budget_alerts(await budgets_in_warning(session_factory, today))
    return {"alerts": alerts[:SHOWN], "more": max(0, len(alerts) - SHOWN)}
