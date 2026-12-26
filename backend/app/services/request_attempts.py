"""Request attempts: one row per try at a provider, with its tokens, prices and cost (US-05)."""
from datetime import datetime
from decimal import Decimal

from sqlalchemy import insert, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.settings import DEMO_PRICE_LIST, REAL_PRICE_LIST, ModelConfig
from app.models import RequestAttempt, provider_id
from app.schemas.chat_format import ChatRequest
from app.services.budgets import Reservation, tokens_of_half_a_reply
from app.services.providers.base import ProviderError, ProviderResult


def model_and_prices(model: ModelConfig) -> dict:
    """What a try saves of the model that answers: its name and its real prices."""
    return {
        "model_name": model.name,
        "input_price_per_million": model.real_price.input_per_1m,
        "output_price_per_million": model.real_price.output_per_1m,
    }


async def start_attempt(
    session: AsyncSession, request_id: int, model: ModelConfig, reservation: Reservation, started_at: datetime
) -> int:
    """Save the try before the provider is called. The prices are copied here, so a
    later price change in the settings file never changes an old request."""
    return await session.scalar(
        insert(RequestAttempt)
        .values(
            request_id=request_id,
            ai_provider_id=provider_id(model.provider),
            budget_month_id=reservation.budget_month_id,
            reserved_amount=reservation.reserved_amount,
            **model_and_prices(model),
            created_at=started_at,
        )
        .returning(RequestAttempt.id)
    )


def _tokens_and_costs(
    model: ModelConfig, tokens_in: int, tokens_out: int, price_list: str
) -> tuple[dict, Decimal]:
    """What's saved of a try that wrote something, and the cost that its budget pays."""
    real_cost, demo_cost, charged_cost = model.attempt_costs(tokens_in, tokens_out, price_list)
    values = {
        "input_tokens": tokens_in,
        "output_tokens": tokens_out,
        "real_cost": real_cost,
        "demo_cost": demo_cost,
    }
    return values, charged_cost


async def finish_attempt(
    session: AsyncSession,
    attempt_id: int,
    model: ModelConfig,
    result: ProviderResult,
    ended_at: datetime,
    price_list: str = REAL_PRICE_LIST,
) -> Decimal:
    """Save what the try took. Gives its cost, for its budget."""
    values, charged_cost = _tokens_and_costs(model, result.tokens_in, result.tokens_out, price_list)
    await session.execute(
        update(RequestAttempt).where(RequestAttempt.id == attempt_id).values(ended_at=ended_at, **values)
    )
    return charged_cost


def nothing_written(price_list: str) -> dict:
    """What's saved of a try that failed before writing anything: no model, no prices, zero tokens, zero cost."""
    return {
        "model_name": None,
        "input_price_per_million": None,
        "output_price_per_million": None,
        "input_tokens": 0,
        "output_tokens": 0,
        "real_cost": Decimal(0),
        "demo_cost": Decimal(0) if price_list == DEMO_PRICE_LIST else None,
    }


async def fail_attempt(
    session: AsyncSession,
    attempt_id: int,
    model: ModelConfig,
    chat: ChatRequest,
    failure: ProviderError,
    ended_at: datetime,
    price_list: str = REAL_PRICE_LIST,
) -> Decimal:
    """Save how the try failed. Gives its cost, for its budget: a half-written reply is paid for."""
    if failure.words_received:
        tokens_in, tokens_out = tokens_of_half_a_reply(chat.messages, chat.max_tokens, failure)
        values, charged_cost = _tokens_and_costs(model, tokens_in, tokens_out, price_list)
    else:
        values, charged_cost = nothing_written(price_list), Decimal(0)
    values |= {
        "ended_at": ended_at,
        "is_failed": True,
        "failure_kind": failure.kind,
        "error_message": str(failure),
    }
    await session.execute(update(RequestAttempt).where(RequestAttempt.id == attempt_id).values(**values))
    return charged_cost
