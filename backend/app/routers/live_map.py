"""Dashboard addresses for the Live map."""
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request

from app.core.db import LARGEST_INTEGER, PositiveInteger
from app.core.timeframe import timeframe_or
from app.schemas.providers import Model, Provider
from app.services.limits import closest_to_their_limit
from app.services.live_map import MapView, Measure, describe_live_map
from app.services.live_map_news import describe_news
from app.services.role_check import approved_without_using
from app.services.top_ups import bring_due_budgets_up_to_date

router = APIRouter()

# Not in main.py's dashboard, whose role check moves the login's "last used": an open map asks this again and again.
news_router = APIRouter(prefix="/api/live-map", dependencies=[Depends(approved_without_using)])


@router.get("/live-map")
async def live_map(
    request: Request,
    measure: Measure = "budget",  # what the thickness of a band stands for
    also: PositiveInteger | None = None,  # an app to draw beside the biggest
    provider: Provider = None,
    model: Model = None,
    span: tuple[datetime, datetime] = timeframe_or("hour"),
) -> dict:
    state = request.app.state
    view = MapView(*span, measure, state.settings.price_list, also, provider, state.clock.now(), model)
    # "Spent this month" is over every app, so every budget whose top-up day has come gets its new month first.
    await bring_due_budgets_up_to_date(state.session_factory, state.clock.today())
    async with state.session_factory() as session:
        return await describe_live_map(session, state.settings, state.providers, view)


# Asked again and again, like the news. It's about the last minute, whatever timeframe and provider the map is of.
@news_router.get("/headroom")
async def headroom(request: Request) -> dict:
    state = request.app.state
    async with state.session_factory() as session:
        return {"apps": await closest_to_their_limit(session, state.clock.now())}


@news_router.get("/news")
async def news(
    request: Request,
    awaited: Annotated[list[PositiveInteger], Query(default_factory=list)],  # of the answer before
    after: Annotated[int | None, Query(ge=0, le=LARGEST_INTEGER)] = None,  # and its "last"
    provider: Provider = None,
    model: Model = None,
) -> dict:
    state = request.app.state
    return await describe_news(state.session_factory, state.clock, after, awaited, provider, model)
