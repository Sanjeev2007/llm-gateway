"""Dashboard addresses for the Apps page: the list of apps, its search box, and the search by key."""
from typing import Annotated

from fastapi import APIRouter, Query, Request

from app.core.db import LARGEST_INTEGER
from app.schemas.apps import AppSearch
from app.schemas.keys import KeySearch
from app.services import app_list, keys
from app.services.role_check import Admin

router = APIRouter()


async def _page(request: Request, search: str = "", after: int | None = None) -> dict:
    state = request.app.state
    page = await app_list.list_apps(state.session_factory, state.clock.now(), state.clock.today(), search, after)
    return {"price_list": state.settings.price_list, **page}


# Never a search here: what's typed may be a part of a key, and an address is kept, as in a browser's history.
@router.get("/apps")
async def list_apps(request: Request, after: Annotated[int | None, Query(ge=1, le=LARGEST_INTEGER)] = None) -> dict:
    return await _page(request, after=after)


# A POST for the same reason, though it only looks: everyone approved may (role_check.py).
@router.post("/apps/search")
async def search_apps(asked: AppSearch, request: Request) -> dict:
    return await _page(request, asked.search, asked.after)


# A POST, because each match is saved as a look, and so that no part of a key ends up in an address.
@router.post("/keys/search")
async def search_keys(search: KeySearch, admin: Admin, request: Request) -> dict:
    state = request.app.state
    matches = await keys.search_keys(state.session_factory, search.part, admin.id, state.clock.now())
    # With the matched apps' rows, because the page may not have loaded them.
    app_ids = [match["app_id"] for match in matches]
    apps = await app_list.list_apps_by_id(state.session_factory, app_ids, state.clock.now(), state.clock.today())
    return {"matches": matches, "apps": apps}
