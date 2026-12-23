"""Dashboard addresses for one app's page."""
from fastapi import APIRouter, Request

from app.app_lookup import AppId, find_app
from app.keys import describe_working_key, list_cancelled_keys
from app.role_check import LoggedIn

router = APIRouter(prefix="/apps")


@router.get("/{app_id}")
async def app_page(app_id: AppId, asker: LoggedIn, request: Request) -> dict:
    async with request.app.state.session_factory() as session:
        app = await find_app(session, app_id)
        return {
            "id": app.id,
            "name": app.name,
            "deleted": app.deleted,
            # Only an admin sees who looked at the key, so for a viewer the audit isn't even read.
            "key": await describe_working_key(session, app_id, with_last_look=asker.role == "admin"),
            "cancelled_keys": await list_cancelled_keys(session, app_id),
        }
