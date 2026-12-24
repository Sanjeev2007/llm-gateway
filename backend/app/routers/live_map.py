"""Dashboard address for the Live map."""
from datetime import datetime

from fastapi import APIRouter, Request

from app.core.timeframe import timeframe_or
from app.services.live_map import describe_live_map

router = APIRouter()


@router.get("/live-map")
async def live_map(request: Request, span: tuple[datetime, datetime] = timeframe_or("hour")) -> dict:
    state = request.app.state
    async with state.session_factory() as session:
        return await describe_live_map(session, state.settings, state.providers, *span)
