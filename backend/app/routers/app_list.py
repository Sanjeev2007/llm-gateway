"""Dashboard addresses for the Apps page: the list of apps, its search box, and the search by key."""
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Request
from sqlalchemy import ColumnElement

from app.core.db import PositiveInteger
from app.core.timeframe import timeframe_or
from app.schemas.apps import AppSearch
from app.schemas.keys import KeySearch
from app.schemas.providers import Model, Provider
from app.services import app_list, keys
from app.services.app_list import SortedBy
from app.services.live_map import MapView, Measure, is_other_app
from app.services.role_check import Admin

router = APIRouter()


def _other_apps(
    request: Request,
    others: bool = False,
    measure: Measure = "budget",
    also: PositiveInteger | None = None,
    provider: Provider = None,
    model: Model = None,
    span: tuple[datetime, datetime] = timeframe_or("3-days"),
) -> ColumnElement[bool] | None:
    """With `others`, the list is only the Live map's "other apps". The rest says which map: what its bands stand for,
    its timeframe, the app added to it and its provider and model."""
    state = request.app.state
    view = MapView(*span, measure, state.settings.price_list, also, provider, state.clock.now(), model)
    return is_other_app(view) if others else None


Only = Annotated[ColumnElement[bool] | None, Depends(_other_apps)]
Sorted = Annotated[SortedBy, Depends()]


async def _page(
    request: Request, only: ColumnElement[bool] | None, by: SortedBy, search: str = "", after: int | None = None
) -> dict:
    state = request.app.state
    now, today = state.clock.now(), state.clock.today()
    page = await app_list.list_apps(state.session_factory, now, today, search, after, only, by)
    return {"price_list": state.settings.price_list, **page}


# Never a search here: what's typed may be a part of a key, and an address is kept, as in a browser's history.
@router.get("/apps")
async def list_apps(request: Request, only: Only, by: Sorted, after: PositiveInteger | None = None) -> dict:
    return await _page(request, only, by, after=after)


# A POST for the same reason, though it only looks: everyone approved may (role_check.py).
@router.post("/apps/search")
async def search_apps(asked: AppSearch, request: Request, only: Only, by: Sorted) -> dict:
    return await _page(request, only, by, asked.search, asked.after)


# A POST, because each match is saved as a look, and so that no part of a key ends up in an address.
@router.post("/keys/search")
async def search_keys(search: KeySearch, admin: Admin, request: Request) -> dict:
    state = request.app.state
    matches = await keys.search_keys(state.session_factory, search.part, admin.id, state.clock.now())
    # With the matched apps' rows, because the page may not have loaded them.
    app_ids = [match["app_id"] for match in matches]
    apps = await app_list.list_apps_by_id(state.session_factory, app_ids, state.clock.now(), state.clock.today())
    return {"matches": matches, "apps": apps}
