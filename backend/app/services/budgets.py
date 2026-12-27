"""Budget checks and reservations (US-06b, US-06c).

The budget row is locked with SELECT ... FOR UPDATE only for the short database
step before calling the provider — never while waiting on a reply.
What admins set and see of a budget is in app_budgets.py.
"""
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
import math

from sqlalchemy import ColumnElement, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import PROVIDER_LABELS, no_budget, over_budget
from app.core.settings import FAKE_PROVIDER, REAL_PRICE_LIST, ModelConfig, Settings
from app.models import AiProvider, Budget, BudgetMonth, provider_id
from app.services.ai_providers import providers_in_settings
from app.services.outages import providers_down
from app.services.providers.base import ProviderError
from app.services.top_ups import bring_budget_up_to_date, month_left, restart_stopped_budget

# One token per UTF-8 byte plus a small margin ensures the reserve is never below the real prompt.
INPUT_TOKEN_MARGIN = 64
TOKENS_PER_MESSAGE = 8
# For a reply that broke off before the provider told how many tokens it was.
CHARACTERS_PER_TOKEN = 4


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
    """The most one try of this request can cost, used to reserve money before calling the provider."""
    return model.active_price(price_list).cost(max_input_tokens(messages), max_tokens)


def tokens_of_a_failed_try(
    messages: list[dict[str, str]], max_tokens: int, failure: ProviderError
) -> tuple[int, int]:
    """The tokens in and out of a reply that broke off: what the provider told, and an estimate for what it didn't.
    Never more than was reserved for.

    A provider that fails before it writes anything is free. If the try was cut off then, what the provider had told
    is paid for: an app decides when it hangs up, and could otherwise spend money that no budget sees."""
    tokens_in, tokens_out = failure.tokens_in, failure.tokens_out
    if failure.characters_written:
        if tokens_in is None:
            tokens_in = math.ceil(sum(len(m["content"]) for m in messages) / CHARACTERS_PER_TOKEN)
        if tokens_out is None:
            tokens_out = math.ceil(failure.characters_written / CHARACTERS_PER_TOKEN)
    elif failure.kind is not None:
        return 0, 0
    return min(tokens_in or 0, max_input_tokens(messages)), min(tokens_out or 0, max_tokens)


def other_real_providers(settings: Settings, current_provider: str) -> list[str]:
    """Other real providers from settings.yaml that an app can choose instead (never Northwind)."""
    providers = set(providers_in_settings(settings)) - {current_provider, FAKE_PROVIDER}
    ordered = [name for name in PROVIDER_LABELS if name in providers]  # in the pages' order
    ordered.extend(sorted(providers - set(ordered)))
    return ordered


def has_no_budget(budget: Budget, month: BudgetMonth) -> bool:
    """$0 a month with nothing left is the same as having no budget at all."""
    return budget.monthly_amount <= 0 and month_left(month) <= 0


async def lock_budgets(session: AsyncSession, app_id: int, providers: set[str]) -> None:
    """Lock the app's budgets at these providers, then all their months, each in the order of their ids.

    For a step that gives money back and reserves it again.
    """
    at_these = select(AiProvider.id).where(AiProvider.name.in_(providers))
    await lock_budgets_where(session, Budget.app_id == app_id, Budget.ai_provider_id.in_(at_these))


async def lock_budgets_where(session: AsyncSession, *which: ColumnElement[bool]) -> None:
    """Lock these budgets, then all their months, each in the order of their ids.

    Everything that locks several budgets or months does it in this order, so that two of them can't wait for each
    other for ever.
    """
    budget_ids = await session.scalars(select(Budget.id).where(*which).order_by(Budget.id).with_for_update())
    await session.execute(
        select(BudgetMonth.id)
        .where(BudgetMonth.budget_id.in_(budget_ids.all()))
        .order_by(BudgetMonth.id)
        .with_for_update()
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
    failed: frozenset[str] = frozenset(),
) -> Reservation:
    """Lock the app's budget for this provider, bring it up to date, check free money and reserve in one step.

    `failed` are the providers that this request was already sent to."""
    budget = await session.scalar(
        select(Budget)
        .where(
            Budget.app_id == app_id,
            Budget.ai_provider_id == provider_id(model.provider),
        )
        .with_for_update()
    )
    if budget is None:
        raise no_budget(model.provider)

    budget_state = await bring_budget_up_to_date(session, budget, today)
    month = budget_state.current_month
    if month is None or has_no_budget(budget, month):
        raise no_budget(model.provider)

    needed = max_request_cost(model, messages, max_tokens, settings.price_list)
    free = month_left(month) - month.reserved_amount
    if needed > free:
        if budget_state.stopped and budget.monthly_amount > 0 and free + budget.monthly_amount >= needed:
            month = await restart_stopped_budget(session, budget=budget, current_month=month, today=today)
        else:
            # A provider that's marked down can't be chosen now, and one that just failed is a bad choice.
            down = await providers_down(session)
            others = [
                name
                for name in other_real_providers(settings, model.provider)
                if not down.get(name) and name not in failed
            ]
            raise over_budget(model.provider, others)

    month.reserved_amount = month.reserved_amount + needed
    return Reservation(budget_month_id=month.id, reserved_amount=needed)


async def settle_request(session: AsyncSession, reservation: Reservation, cost: Decimal) -> None:
    """Charge the active price list's cost and release the reservation on the month the try started in.

    If newer budget months were created while this try was waiting, move the unused
    part of its reserve into every newer month's carried_over_amount in the same transaction.
    """
    month = await session.scalar(
        select(BudgetMonth).where(BudgetMonth.id == reservation.budget_month_id).with_for_update()
    )
    if month is None:
        raise RuntimeError(f"Budget month {reservation.budget_month_id} vanished before settling.")
    month.spent_amount = month.spent_amount + cost
    month.reserved_amount = month.reserved_amount - reservation.reserved_amount

    unused = reservation.reserved_amount - cost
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
