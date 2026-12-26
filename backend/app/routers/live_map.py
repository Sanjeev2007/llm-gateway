"""Dashboard address for the Live map."""
from datetime import datetime

from fastapi import APIRouter, Request

from app.core.db import PositiveInteger
from app.core.timeframe import timeframe_or
from app.schemas.providers import Provider
from app.services.live_map import MapView, Measure, describe_live_map
from app.services.top_ups import bring_due_budgets_up_to_date

router = APIRouter()


@router.get("/live-map")
async def live_map(
    request: Request,
    measure: Measure = "budget",  # what the thickness of a band stands for
    also: PositiveInteger | None = None,  # an app to draw beside the biggest
    provider: Provider = None,
    span: tuple[datetime, datetime] = timeframe_or("hour"),
) -> dict:
    state = request.app.state
    view = MapView(*span, measure, state.settings.price_list, also, provider, state.clock.now())
    # "Spent this month" is over every app, so every budget whose top-up day has come gets its new month first.
    await bring_due_budgets_up_to_date(state.session_factory, state.clock.today())
    async with state.session_factory() as session:
        return await describe_live_map(session, state.settings, state.providers, view)
