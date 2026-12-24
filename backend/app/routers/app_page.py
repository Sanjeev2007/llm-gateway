"""Dashboard addresses for one app's page."""
from fastapi import APIRouter, Request
from sqlalchemy import select

from app.models import GatewayKey
from app.models import Request as SentRequest
from app.services.app_budgets import describe_budgets
from app.services.app_list import LAST_USED
from app.services.app_lookup import AppId, find_app
from app.services.developers import list_developers
from app.services.keys import describe_working_key, list_cancelled_keys
from app.services.role_check import LoggedIn
from app.services.top_ups import bring_due_budgets_up_to_date

router = APIRouter(prefix="/apps")


@router.get("/{app_id}")
async def app_page(app_id: AppId, asker: LoggedIn, request: Request) -> dict:
    state = request.app.state
    today = state.clock.today()
    # A budget that wasn't used since its top-up day still has last month as its newest.
    await bring_due_budgets_up_to_date(state.session_factory, today, [app_id])
    async with state.session_factory() as session:
        app = await find_app(session, app_id)
        # Through all of the app's keys, cancelled ones too.
        last_used = await session.scalar(
            select(LAST_USED)
            .join(GatewayKey, GatewayKey.id == SentRequest.gateway_key_id)
            .where(GatewayKey.app_id == app_id)
        )
        return {
            "id": app.id,
            "name": app.name,
            "deleted": app.is_deleted,
            "last_used": last_used,
            "price_list": state.settings.price_list,
            # Only an admin sees who looked at the key, so for a viewer the audit isn't even read.
            "key": await describe_working_key(session, app_id, with_last_look=asker.role == "admin"),
            "cancelled_keys": await list_cancelled_keys(session, app_id),
            "developers": await list_developers(session, app_id),
            "budgets": await describe_budgets(session, app_id, today, app.is_deleted),
            "limits": {
                "requests_per_minute": app.max_requests_per_minute,
                "tokens_per_minute": app.max_tokens_per_minute,
                "max_running": app.max_running_requests,
            },
        }
