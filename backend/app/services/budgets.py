"""Budget checks and reservations (US-06b, US-06c).

The budget row is locked with SELECT ... FOR UPDATE only for the short database
step before calling the provider — never while waiting on a reply.
What admins set and see of a budget is in app_budgets.py.
"""
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import no_budget, over_budget
from app.core.settings import FAKE_PROVIDER, REAL_PRICE_LIST, ModelConfig, Settings
from app.models import AiProvider, Budget, BudgetMonth
from app.services.outages import providers_down
from app.services.top_ups import bring_budget_up_to_date, month_left, restart_stopped_budget

# One token per UTF-8 byte plus a small margin ensures the reserve is never below the real prompt.
INPUT_TOKEN_MARGIN = 64
TOKENS_PER_MESSAGE = 8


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
    """The most this request can cost, used to reserve money before calling the provider."""
    return model.active_price(price_list).cost(max_input_tokens(messages), max_tokens)


def other_real_providers(settings: Settings, current_provider: str) -> list[str]:
    """Other real providers from settings.yaml that an app can choose instead (never Northwind)."""
    providers = {cfg.provider for cfg in settings.models.values()} - {current_provider, FAKE_PROVIDER}
    preferred_order = ("openai", "anthropic")
    ordered = [name for name in preferred_order if name in providers]
    ordered.extend(sorted(providers - set(ordered)))
    return ordered


def has_no_budget(budget: Budget, month: BudgetMonth) -> bool:
    """$0 a month with nothing left is the same as having no budget at all."""
    return budget.monthly_amount <= 0 and month_left(month) <= 0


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
    """Lock the app's budget for this provider, bring it up to date, check free money and reserve in one step."""
    budget = await session.scalar(
        select(Budget)
        .where(
            Budget.app_id == app_id,
            Budget.ai_provider_id == select(AiProvider.id).where(AiProvider.name == model.provider).scalar_subquery(),
        )
        .with_for_update()
    )
    if budget is None:
        raise no_budget(model.provider)

    budget_state = await bring_budget_up_to_date(session, budget, today)
    month = budget_state.current_month
    if month is None:
        raise no_budget(model.provider)

    if has_no_budget(budget, month):
        raise no_budget(model.provider)

    needed = max_request_cost(model, messages, max_tokens, settings.price_list)
    free = month_left(month) - month.reserved_amount
    if needed > free:
        if budget_state.stopped and budget.monthly_amount > 0 and free + budget.monthly_amount >= needed:
            month = await restart_stopped_budget(session, budget=budget, current_month=month, today=today)
        else:
            # A provider that's marked down can't be chosen now, so it isn't suggested.
            down = await providers_down(session)
            others = [name for name in other_real_providers(settings, model.provider) if not down.get(name)]
            raise over_budget(model.provider, others)

    month.reserved_amount = month.reserved_amount + needed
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
    part of its reserve into every newer month's carried_over_amount in the same transaction.
    """
    month = await session.scalar(
        select(BudgetMonth).where(BudgetMonth.id == budget_month_id).with_for_update()
    )
    if month is None:
        raise RuntimeError(f"Budget month {budget_month_id} vanished before settling.")
    month.spent_amount = month.spent_amount + cost
    month.reserved_amount = month.reserved_amount - reserved_amount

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
            newer_month.carried_over_amount = newer_month.carried_over_amount + unused
