"""Parts: one row per try at a provider, with its tokens, prices and cost (US-05)."""
from datetime import datetime
from decimal import Decimal

from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.settings import DEMO_PRICE_LIST, REAL_PRICE_LIST, ModelConfig
from app.models import Part
from app.services.providers.base import ProviderError, ProviderResult


async def start_part(session: AsyncSession, request_id: str, model: ModelConfig, started_at: datetime) -> int:
    """Save the try before the provider is called. The prices are copied here, so a
    later price change in the settings file never changes an old request."""
    part = Part(
        request_id=request_id,
        company=model.provider,
        started_at=started_at,
        model=model.name,
        input_price=model.real_price.input_per_1m,
        output_price=model.real_price.output_per_1m,
    )
    session.add(part)
    await session.flush()
    return part.id


async def finish_part(
    session: AsyncSession,
    part_id: int,
    model: ModelConfig,
    result: ProviderResult,
    ended_at: datetime,
    price_list: str = REAL_PRICE_LIST,
) -> Decimal:
    real_cost, demo_cost, charged_cost = model.part_costs(result.tokens_in, result.tokens_out, price_list)
    await session.execute(
        update(Part)
        .where(Part.id == part_id)
        .values(
            ended_at=ended_at,
            tokens_in=result.tokens_in,
            tokens_out=result.tokens_out,
            real_cost=real_cost,
            demo_cost=demo_cost,
        )
    )
    return charged_cost


async def fail_part(
    session: AsyncSession,
    part_id: int,
    failure: ProviderError,
    ended_at: datetime,
    price_list: str = REAL_PRICE_LIST,
) -> None:
    values: dict = {"ended_at": ended_at, "failed": True, "error": str(failure)}
    if not failure.words_received:
        # It failed before writing anything: no model, no prices, zero tokens, zero cost.
        values |= {
            "model": None,
            "input_price": None,
            "output_price": None,
            "tokens_in": 0,
            "tokens_out": 0,
            "real_cost": Decimal(0),
            "demo_cost": Decimal(0) if price_list == DEMO_PRICE_LIST else None,
        }
    # With words received, tokens and cost stay empty (unknown). Charging an
    # estimate for a half-written reply is task 73, in Phase 2.
    await session.execute(update(Part).where(Part.id == part_id).values(**values))
