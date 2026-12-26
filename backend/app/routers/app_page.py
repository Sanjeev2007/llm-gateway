"""Dashboard addresses for one app's page."""
from fastapi import APIRouter, Request

from app.services.alerts import budgets_in_warning
from app.services.app_budgets import describe_budgets
from app.services.app_list import last_uses
from app.services.app_lookup import AppId, find_app
from app.services.developers import list_developers
from app.services.keys import describe_working_key, list_cancelled_keys
from app.services.role_check import LoggedIn

router = APIRouter(prefix="/apps")


@router.get("/{app_id}")
async def app_page(app_id: AppId, asker: LoggedIn, request: Request) -> dict:
    state = request.app.state
    today = state.clock.today()
    # First, because it also adds the months that are due: a budget that wasn't used since its top-up day still has
    # last month as its newest.
    warnings = await budgets_in_warning(state.session_factory, today, [app_id])
    async with state.session_factory() as session:
        app = await find_app(session, app_id)
        return {
            "id": app.id,
            "name": app.name,
            "deleted": app.is_deleted,
            "last_used": (await last_uses(session, [app_id])).get(app_id),
            "price_list": state.settings.price_list,
            # Only an admin sees who looked at the key, so for a viewer the audit isn't even read.
            "key": await describe_working_key(session, app_id, with_last_look=asker.role == "admin"),
            "cancelled_keys": await list_cancelled_keys(session, app_id),
            "developers": await list_developers(session, app_id),
            "budgets": await describe_budgets(
                session, app_id, today, app.is_deleted, in_warning={warning.month.budget_id for warning in warnings}
            ),
            "limits": {
                "requests_per_minute": app.max_requests_per_minute,
                "tokens_per_minute": app.max_tokens_per_minute,
                "max_running": app.max_running_requests,
            },
        }
