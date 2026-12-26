"""Dashboard addresses for the usage numbers: of all apps, for the Usage page, and of one app."""
from datetime import datetime

from fastapi import APIRouter, Request

from app.core.db import PositiveInteger
from app.core.timeframe import timeframe_or
from app.schemas.providers import Provider
from app.services.app_lookup import AppId
from app.services.usage import describe_budget_bars, describe_usage

router = APIRouter()


@router.get("/usage")
async def show_usage(
    request: Request, span: tuple[datetime, datetime] = timeframe_or("month"), provider: Provider = None
) -> dict:
    state = request.app.state
    return await describe_usage(state.session_factory, state.settings.price_list, *span, provider=provider)


@router.get("/usage/budgets")
async def show_budgets(request: Request, show: PositiveInteger = 12) -> dict:
    state = request.app.state
    return await describe_budget_bars(state.session_factory, state.clock.today(), show)


@router.get("/apps/{app_id}/usage")
async def show_app_usage(
    app_id: AppId,
    request: Request,
    span: tuple[datetime, datetime] = timeframe_or("month"),
    provider: Provider = None,
) -> dict:
    state = request.app.state
    return await describe_usage(state.session_factory, state.settings.price_list, *span, app_id, provider)
