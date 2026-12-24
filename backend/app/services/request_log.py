"""Writing to the request log (US-07)."""
from datetime import datetime
from decimal import Decimal

from sqlalchemy import update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.request_ids import make_request_id
from app.core.text import clean_text
from app.models import Request


async def save_request(
    session: AsyncSession,
    *,
    app_name: str | None,
    key_id: int | None,
    status: str,
    prompt: str,
    sent_at: datetime,
    reason: str | None = None,
    reserved_amount: Decimal | None = None,
    budget_month_id: int | None = None,
) -> str:
    """Add the request's row and give its ID. If the ID is taken, another random part is tried."""
    for _ in range(20):
        request_id = make_request_id(app_name, sent_at)
        saved = await session.scalar(
            insert(Request)
            .values(
                request_id=request_id,
                key_id=key_id,
                status=status,
                reason=reason,
                prompt=clean_text(prompt),
                reserved_amount=reserved_amount,
                budget_month_id=budget_month_id,
                sent_at=sent_at,
            )
            .on_conflict_do_nothing(index_elements=[Request.request_id])
            .returning(Request.request_id)
        )
        if saved is not None:
            return saved
    raise RuntimeError("Could not find a free request ID.")


async def finish_request(
    session: AsyncSession,
    request_id: str,
    *,
    status: str,
    reason: str | None = None,
    reply: str | None = None,
    received_at: datetime | None = None,
) -> None:
    """Write how the request ended. Status and reason repeat what the parts say, which is
    safe because they are written once and never change after."""
    await session.execute(
        update(Request)
        .where(Request.request_id == request_id)
        .values(
            status=status,
            reason=reason,
            reply=reply,
            received_at=received_at,
        )
    )
