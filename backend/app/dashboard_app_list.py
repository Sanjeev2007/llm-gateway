"""Dashboard addresses for the Apps page: the list of apps, and the search by key."""
from typing import Annotated

from fastapi import APIRouter, Request
from pydantic import BaseModel, StringConstraints

from app import app_list, keys
from app.role_check import Admin
from app.top_ups import bring_due_budgets_up_to_date

router = APIRouter()


@router.get("/apps")
async def list_apps(request: Request) -> dict:
    state = request.app.state
    # An app that wasn't used since its top-up day still has last month as its newest.
    await bring_due_budgets_up_to_date(state.session_factory, state.clock.today())
    async with state.session_factory() as session:
        apps = await app_list.list_apps(session, state.clock.now(), state.clock.today())
    return {"price_list": state.settings.price_list, "apps": apps}


class KeySearch(BaseModel):
    part: Annotated[str, StringConstraints(strip_whitespace=True)]


# A POST, because each match is saved as a look, and so that no part of a key ends up in an address.
@router.post("/keys/search")
async def search_keys(search: KeySearch, admin: Admin, request: Request) -> dict:
    state = request.app.state
    return {"matches": await keys.search_keys(state.session_factory, search.part, admin.username, state.clock.now())}
