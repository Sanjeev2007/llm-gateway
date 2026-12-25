"""Dashboard addresses for the usage numbers: of all apps, for the Usage page, and of one app."""
from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Request

from app.core.timeframe import timeframe_or
from app.schemas.budgets import PROVIDERS
from app.services.app_lookup import AppId
from app.services.usage import describe_usage

router = APIRouter()

# Left out: all providers. A name that's none of them is refused.
Provider = Literal[PROVIDERS] | None


@router.get("/usage")
async def show_usage(
    request: Request, span: tuple[datetime, datetime] = timeframe_or("month"), provider: Provider = None
) -> dict:
    state = request.app.state
    return await describe_usage(state.session_factory, state.settings.price_list, *span, provider=provider)


@router.get("/apps/{app_id}/usage")
async def show_app_usage(
    app_id: AppId,
    request: Request,
    span: tuple[datetime, datetime] = timeframe_or("month"),
    provider: Provider = None,
) -> dict:
    state = request.app.state
    return await describe_usage(state.session_factory, state.settings.price_list, *span, app_id, provider)
