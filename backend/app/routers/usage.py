"""Dashboard addresses for the usage numbers: of all apps, for the Usage page, and of one app."""
from datetime import datetime

from fastapi import APIRouter, Request, Response

from app.core.db import PositiveInteger
from app.core.timeframe import timeframe_or
from app.schemas.providers import Provider
from app.services.app_lookup import AppId
from app.services.usage import describe_budget_bars, describe_usage, describe_usage_csv

router = APIRouter()


@router.get("/usage")
async def show_usage(
    request: Request, span: tuple[datetime, datetime] = timeframe_or("month"), provider: Provider = None
) -> dict:
    state = request.app.state
    return await describe_usage(state.session_factory, state.settings.price_list, *span, provider=provider)


@router.get("/usage.csv")
async def download_usage(
    request: Request, span: tuple[datetime, datetime] = timeframe_or("month"), provider: Provider = None
) -> Response:
    state = request.app.state
    text = await describe_usage_csv(state.session_factory, state.settings.price_list, *span, provider)
    first_day, last_day = (moment.astimezone().date() for moment in span)
    name = f"usage-{first_day}-to-{last_day}{f'-{provider}' if provider else ''}.csv"
    # The mark at the start makes Excel read the names as UTF-8, as Numbers does anyway.
    return Response(
        text.encode("utf-8-sig"),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{name}"'},
    )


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
