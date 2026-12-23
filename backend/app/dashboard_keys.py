"""Dashboard addresses for an app's key: create, show and cancel."""
from fastapi import APIRouter, Request
from pydantic import BaseModel

from app import keys
from app.app_lookup import AppId
from app.role_check import Admin

router = APIRouter(prefix="/apps/{app_id}/key")


class WhichKey(BaseModel):
    key_id: int


@router.post("/create")
async def create_key(app_id: AppId, admin: Admin, request: Request) -> dict[str, str]:
    state = request.app.state
    return {"key": await keys.create_key(state.session_factory, app_id, admin.username, state.clock.now())}


# A POST, because each look is saved.
@router.post("/show")
async def show_key(app_id: AppId, admin: Admin, request: Request) -> dict[str, str]:
    state = request.app.state
    return {"key": await keys.show_key(state.session_factory, app_id, admin.username, state.clock.now())}


@router.post("/cancel", status_code=204)
async def cancel_key(app_id: AppId, which: WhichKey, admin: Admin, request: Request) -> None:
    state = request.app.state
    await keys.cancel_key(state.session_factory, app_id, which.key_id, admin.username, state.clock.now())
