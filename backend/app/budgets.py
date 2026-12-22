"""Budget checks and reservations (US-06b, US-06c).

The budget row is locked with SELECT ... FOR UPDATE only for the short database
step before calling the company — never while waiting on a reply.
"""
from dataclasses import dataclass
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.errors import no_budget, over_budget
from app.models import Budget, BudgetMonth
from app.settings import REAL_PRICE_LIST, ModelConfig, Settings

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


def month_left(month: BudgetMonth) -> Decimal:
    return month.carried_over + month.added - month.spent


async def reserve_for_request(
    session: AsyncSession,
    *,
    app_id: int,
    model: ModelConfig,
    messages: list[dict[str, str]],
    max_tokens: int,
    settings: Settings,
) -> Reservation:
    """Lock the app's budget for this company, check free money and reserve in one step."""
    budget = await session.scalar(
        select(Budget).where(Budget.app_id == app_id, Budget.company == model.company).with_for_update()
    )
    if budget is None:
        raise no_budget(model.company)

    month = await session.scalar(
        select(BudgetMonth)
        .where(BudgetMonth.budget_id == budget.id)
        .order_by(BudgetMonth.starts_on.desc(), BudgetMonth.id.desc())
        .limit(1)
        .with_for_update()
    )
    if month is None:
        raise no_budget(model.company)

    left = month_left(month)
    if budget.monthly_amount <= 0 and left <= 0:
        raise no_budget(model.company)

    needed = max_request_cost(model, messages, max_tokens, settings.price_list)
    free = left - month.reserved
    if needed > free:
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
    """Charge the active price list's cost and release the reservation on the month the request started in."""
    month = await session.scalar(
        select(BudgetMonth).where(BudgetMonth.id == budget_month_id).with_for_update()
    )
    if month is None:
        raise RuntimeError(f"Budget month {budget_month_id} vanished before settling.")
    month.spent = month.spent + cost
    month.reserved = month.reserved - reserved_amount
