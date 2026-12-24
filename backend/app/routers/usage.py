"""Dashboard address for the Usage page: the last 7 days of the request log, added up by app."""
from collections.abc import Mapping
from datetime import datetime, timedelta

from fastapi import APIRouter, Request
from sqlalchemy import Select, func, select, true

from app.core.settings import DEMO_PRICE_LIST
from app.core.text import money_text
from app.models import App, GatewayKey, RequestAttempt
from app.models import Request as SavedRequest

router = APIRouter()

COUNTS = ("requests", "done", "refused", "failed", "tokens_in", "tokens_out")
COSTS = ("real_cost", "demo_cost")


def _usage_by_app(since: datetime, price_list: str) -> Select:
    """One row per app with a request since then, and one without an app, the last, for all made-up keys."""
    # Each request's attempts are added up first: joined as they are, a request with two attempts would count twice.
    attempts = (
        select(
            func.sum(RequestAttempt.input_tokens).label("tokens_in"),
            func.sum(RequestAttempt.output_tokens).label("tokens_out"),
            func.sum(RequestAttempt.real_cost).label("real_cost"),
            func.sum(RequestAttempt.demo_cost).label("demo_cost"),
        )
        .where(RequestAttempt.request_id == SavedRequest.id)
        .lateral()
    )
    totals = {column.name: func.coalesce(func.sum(column), 0) for column in attempts.c}
    cost = totals["demo_cost" if price_list == DEMO_PRICE_LIST else "real_cost"]
    return (
        select(
            App.id,
            App.name,
            App.is_deleted,
            func.count().label("requests"),
            func.count().filter(SavedRequest.status == "done").label("done"),
            func.count().filter(SavedRequest.status == "refused").label("refused"),
            func.count().filter(SavedRequest.status == "failed").label("failed"),
            *(total.label(name) for name, total in totals.items()),
            func.max(SavedRequest.created_at).label("last_request"),
        )
        .select_from(SavedRequest)
        .outerjoin(GatewayKey, GatewayKey.id == SavedRequest.gateway_key_id)
        .outerjoin(App, App.id == GatewayKey.app_id)
        .join(attempts, true())  # always one row, of empty values when there's no attempt
        .where(SavedRequest.created_at >= since)
        .group_by(App.id)
        .order_by(App.id.is_(None), cost.desc(), func.lower(App.name))
    )


def _as_sent(usage: Mapping) -> dict:
    # int: PostgreSQL adds up whole numbers to a Decimal, which would be sent as text.
    return {name: int(usage[name]) for name in COUNTS} | {name: money_text(usage[name]) for name in COSTS}


@router.get("/usage")
async def show_usage(request: Request) -> dict:
    state = request.app.state
    since = state.clock.now() - timedelta(days=7)
    async with state.session_factory() as session:
        rows = (await session.execute(_usage_by_app(since, state.settings.price_list))).mappings().all()
    return {
        "price_list": state.settings.price_list,
        # From the rows, so that the two can't disagree.
        "total": _as_sent({name: sum(row[name] for row in rows) for name in COUNTS + COSTS}),
        "apps": [
            {
                "app": (
                    None
                    if row["id"] is None
                    else {"id": row["id"], "name": row["name"], "deleted": row["is_deleted"]}
                ),
                **_as_sent(row),
                "last_request": row["last_request"],
            }
            for row in rows
        ],
    }
