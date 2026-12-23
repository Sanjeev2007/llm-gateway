"""Dashboard addresses for one app's page."""
from fastapi import APIRouter, Request
from sqlalchemy import select

from app.app_list import LAST_USED
from app.app_lookup import AppId, find_app
from app.developers import list_developers
from app.keys import describe_working_key, list_cancelled_keys
from app.models import Key
from app.models import Request as SentRequest
from app.role_check import LoggedIn

router = APIRouter(prefix="/apps")


@router.get("/{app_id}")
async def app_page(app_id: AppId, asker: LoggedIn, request: Request) -> dict:
    async with request.app.state.session_factory() as session:
        app = await find_app(session, app_id)
        # Through all of the app's keys, cancelled ones too.
        last_used = await session.scalar(
            select(LAST_USED).join(Key, Key.id == SentRequest.key_id).where(Key.app_id == app_id)
        )
        return {
            "id": app.id,
            "name": app.name,
            "deleted": app.deleted,
            "last_used": last_used,
            # Only an admin sees who looked at the key, so for a viewer the audit isn't even read.
            "key": await describe_working_key(session, app_id, with_last_look=asker.role == "admin"),
            "cancelled_keys": await list_cancelled_keys(session, app_id),
            "developers": await list_developers(session, app_id),
        }
