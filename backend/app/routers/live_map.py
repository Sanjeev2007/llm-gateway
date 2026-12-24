"""Dashboard address for the Live map."""
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Query, Request

from app.core.db import LARGEST_INTEGER
from app.core.timeframe import timeframe_or
from app.services.live_map import describe_live_map

router = APIRouter()


@router.get("/live-map")
async def live_map(
    request: Request,
    also: Annotated[int | None, Query(ge=1, le=LARGEST_INTEGER)] = None,  # an app to draw beside the busiest
    span: tuple[datetime, datetime] = timeframe_or("hour"),
) -> dict:
    state = request.app.state
    async with state.session_factory() as session:
        return await describe_live_map(session, state.settings, state.providers, *span, also)
