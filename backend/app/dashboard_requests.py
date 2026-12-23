"""Dashboard addresses for the Requests pages."""
from datetime import timedelta

from fastapi import APIRouter, Request
from sqlalchemy import Row, select, tuple_

from app.dashboard_errors import bad_request
from app.models import Request as SavedRequest
from app.request_queries import request_rows
from app.settings import Settings
from app.text import money_text

router = APIRouter(prefix="/requests")

PAGE_SIZE = 50


def _asked_company(row: Row, settings: Settings) -> str | None:
    """The company of the model the app asked for. None when that can't be told."""
    model = settings.models.get((row.asked_model or "").strip())
    return model.company if model else None


def _summary(row: Row, settings: Settings) -> dict:
    """What the list and a request's page both show."""
    took = row.received_at and row.received_at - row.sent_at
    return {
        "request_id": row.request_id,
        "app": None if row.app_id is None else {"name": row.app_name, "deleted": row.app_deleted},
        "status": row.status,
        "reason": row.reason,
        # The company that answered isn't the one the app asked for.
        "backup": _asked_company(row, settings) not in (None, row.company),
        "real_cost": money_text(row.real_cost),
        "demo_cost": money_text(row.demo_cost),
        "took_ms": None if took is None else round(took / timedelta(milliseconds=1)),
        "sent_at": row.sent_at,
    }


@router.get("")
async def list_requests(request: Request, before: str | None = None) -> dict:
    settings = request.app.state.settings
    # One more than a page, to say if there are more.
    page = request_rows().order_by(SavedRequest.sent_at.desc(), SavedRequest.request_id.desc()).limit(PAGE_SIZE + 1)
    async with request.app.state.session_factory() as session:
        if before is not None:
            sent_at = await session.scalar(select(SavedRequest.sent_at).where(SavedRequest.request_id == before))
            if sent_at is None:
                raise bad_request("before: there is no such request")
            # Older than the last row shown, or sent at the same moment with a smaller ID.
            page = page.where(tuple_(SavedRequest.sent_at, SavedRequest.request_id) < (sent_at, before))
        rows = (await session.execute(page)).all()
    return {
        "price_list": settings.price_list,
        "more": len(rows) > PAGE_SIZE,
        "requests": [
            _summary(row, settings) | {"tokens_in": row.tokens_in, "tokens_out": row.tokens_out}
            for row in rows[:PAGE_SIZE]
        ],
    }
