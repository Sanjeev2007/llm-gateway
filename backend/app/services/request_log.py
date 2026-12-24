"""Writing to the request log (US-07)."""
from datetime import datetime
from decimal import Decimal

from sqlalchemy import Row, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.request_ids import make_request_code
from app.core.text import clean_text
from app.models import Request


async def save_request(
    session: AsyncSession,
    *,
    app_name: str | None,
    gateway_key_id: int | None,
    status: str,
    prompt: str,
    sent_at: datetime,
    reason: str | None = None,
    reserved_amount: Decimal | None = None,
    budget_month_id: int | None = None,
) -> Row[tuple[int, str]]:
    """Add the request's row and give its `id` and `request_code`. If the code is taken, another one is tried."""
    for _ in range(20):
        saved = await session.execute(
            insert(Request)
            .values(
                gateway_key_id=gateway_key_id,
                budget_month_id=budget_month_id,
                request_code=make_request_code(app_name, sent_at),
                prompt=clean_text(prompt),
                reserved_amount=reserved_amount,
                status=status,
                status_reason=reason,
                created_at=sent_at,
            )
            .on_conflict_do_nothing(index_elements=[Request.request_code])
            .returning(Request.id, Request.request_code)
        )
        if request := saved.one_or_none():
            return request
    raise RuntimeError("Could not find a free request code.")


async def finish_request(
    session: AsyncSession,
    request_id: int,
    *,
    status: str,
    reason: str | None = None,
    reply: str | None = None,
    replied_at: datetime | None = None,
) -> None:
    """Write how the request ended. Status and reason repeat what the attempts say, which is
    safe because they are written once and never change after."""
    await session.execute(
        update(Request)
        .where(Request.id == request_id)
        .values(
            status=status,
            status_reason=reason,
            reply=reply,
            replied_at=replied_at,
        )
    )
