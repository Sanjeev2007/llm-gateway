"""Dashboard address for the Live map."""
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Query, Request

from app.core.db import LARGEST_INTEGER
from app.core.timeframe import timeframe_or
from app.services.live_map import describe_live_map
from app.services.top_ups import bring_due_budgets_up_to_date

router = APIRouter()


@router.get("/live-map")
async def live_map(
    request: Request,
    also: Annotated[int | None, Query(ge=1, le=LARGEST_INTEGER)] = None,  # an app to draw beside the busiest
    span: tuple[datetime, datetime] = timeframe_or("hour"),
) -> dict:
    state = request.app.state
    # "Spent this month" is over every app, so every budget whose top-up day has come gets its new month first.
    await bring_due_budgets_up_to_date(state.session_factory, state.clock.today())
    async with state.session_factory() as session:
        return await describe_live_map(session, state.settings, state.providers, *span, also)
