"""Budget checks and reservations (US-06b, US-06c).

The budget row is locked with SELECT ... FOR UPDATE only for the short database
step before calling the company — never while waiting on a reply.
"""
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.errors import no_budget, over_budget
from app.models import Budget, BudgetMonth
from app.settings import REAL_PRICE_LIST, ModelConfig, Settings
from app.top_ups import bring_budget_up_to_date, month_left, restart_stopped_budget

# One token per UTF-8 byte plus a small margin ensures the reserve is never below the real prompt.
INPUT_TOKEN_MARGIN = 64
TOKENS_PER_MESSAGE = 8
FAKE_COMPANY = "northwind"


@dataclass(frozen=True)
class Reservation:
    budget_month_id: int
    reserved_amount: Decimal


def max_input_tokens(messages: list[dict[str, str]]) -> int:
    message_bytes = sum(len(m["role"].encode("utf-8")) + len(m["content"].encode("utf-8")) for m in messages)
    return message_bytes + len(messages) * TOKENS_PER_MESSAGE + INPUT_TOKEN_MARGIN


def max_request_cost(
    model: ModelConfig, messages: list[dict[str, str]], max_tokens: int, price_list: str = REAL_PRICE_LIST
) -> Decimal:
    """The most this request can cost, used to reserve money before calling the company."""
    return model.active_price(price_list).cost(max_input_tokens(messages), max_tokens)


def other_real_companies(settings: Settings, current_company: str) -> list[str]:
    """Other real companies from settings.yaml that an app can choose instead (never Northwind)."""
    companies = {cfg.company for cfg in settings.models.values()} - {current_company, FAKE_COMPANY}
    preferred_order = ("openai", "anthropic")
    ordered = [name for name in preferred_order if name in companies]
    ordered.extend(sorted(companies - set(ordered)))
    return ordered


async def add_budgets(
    session: AsyncSession, app_id: int, amounts: dict[str, tuple[Decimal, Decimal | None]], today: date
) -> None:
    """Give an app a budget at each of these companies, with a first month starting today.

    `amounts` has the monthly amount and the alert level (None is no alert) by company.
    """
    budgets = [
        Budget(app_id=app_id, company=company, monthly_amount=monthly_amount, alert_amount=alert_amount)
        for company, (monthly_amount, alert_amount) in amounts.items()
    ]
    session.add_all(budgets)
    await session.flush()  # gives the budgets their ids
    session.add_all(
        BudgetMonth(budget_id=budget.id, starts_on=today, added=budget.monthly_amount) for budget in budgets
    )


async def reserve_for_request(
    session: AsyncSession,
    *,
    app_id: int,
    model: ModelConfig,
    messages: list[dict[str, str]],
    max_tokens: int,
    settings: Settings,
    today: date,
) -> Reservation:
    """Lock the app's budget for this company, bring it up to date, check free money and reserve in one step."""
    budget = await session.scalar(
        select(Budget).where(Budget.app_id == app_id, Budget.company == model.company).with_for_update()
    )
    if budget is None:
        raise no_budget(model.company)

    budget_state = await bring_budget_up_to_date(session, budget, today)
    month = budget_state.current_month
    if month is None:
        raise no_budget(model.company)

    left = month_left(month)
    if budget.monthly_amount <= 0 and left <= 0:
        raise no_budget(model.company)

    needed = max_request_cost(model, messages, max_tokens, settings.price_list)
    free = left - month.reserved
    if needed > free:
        if budget_state.stopped and budget.monthly_amount > 0 and free + budget.monthly_amount >= needed:
            month = await restart_stopped_budget(session, budget=budget, current_month=month, today=today)
        else:
            raise over_budget(model.company, other_real_companies(settings, model.company))

    month.reserved = month.reserved + needed
    return Reservation(budget_month_id=month.id, reserved_amount=needed)


async def settle_request(
    session: AsyncSession,
    *,
    budget_month_id: int,
    reserved_amount: Decimal,
    cost: Decimal,
) -> None:
    """Charge the active price list's cost and release the reservation on the month the request started in.

    If newer budget months were created while this request was waiting, move the unused
    part of its reserve into every newer month's carried_over in the same transaction.
    """
    month = await session.scalar(
        select(BudgetMonth).where(BudgetMonth.id == budget_month_id).with_for_update()
    )
    if month is None:
        raise RuntimeError(f"Budget month {budget_month_id} vanished before settling.")
    month.spent = month.spent + cost
    month.reserved = month.reserved - reserved_amount

    unused = reserved_amount - cost
    if unused != 0:
        newer_months = (
            await session.scalars(
                select(BudgetMonth)
                .where(BudgetMonth.budget_id == month.budget_id, BudgetMonth.id > month.id)
                .order_by(BudgetMonth.id.asc())
                .with_for_update()
            )
        ).all()
        for newer_month in newer_months:
            newer_month.carried_over = newer_month.carried_over + unused
