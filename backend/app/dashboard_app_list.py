"""Dashboard addresses for the Apps page: the list of apps, and the search by key."""
from fastapi import APIRouter, Request

from app import app_list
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
