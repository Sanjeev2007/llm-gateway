"""Dashboard addresses that change apps and their developers."""
from typing import Annotated

from fastapi import APIRouter, Path, Request

from app.core.db import LARGEST_INTEGER
from app.schemas.apps import NewApp, NewDeveloper, NewEmail, NewName, SeenKey
from app.services import apps, developers
from app.services.app_lookup import AppId
from app.services.role_check import Admin

router = APIRouter()

DeveloperId = Annotated[int, Path(ge=1, le=LARGEST_INTEGER)]


@router.post("/apps")
async def add_app(new: NewApp, admin: Admin, request: Request) -> dict:
    state = request.app.state
    app = await apps.add_app(
        state.session_factory,
        name=new.name,
        limits={
            "max_requests_per_minute": new.requests_per_minute,
            "max_tokens_per_minute": new.tokens_per_minute,
            "max_running_requests": new.max_running,
        },
        developers=[(developer.name, developer.email) for developer in new.developers],
        amounts={budget.provider: (budget.monthly_amount, budget.alert_amount) for budget in new.budgets},
        admin=admin.username,
        now=state.clock.now(),
    )
    return {"id": app.id, "name": app.name}


@router.post("/apps/{app_id}/rename")
async def rename_app(app_id: AppId, new: NewName, admin: Admin, request: Request) -> dict:
    state = request.app.state
    app = await apps.rename_app(state.session_factory, app_id, new.name, admin.username, state.clock.now())
    return {"id": app.id, "name": app.name}


@router.post("/apps/{app_id}/delete", status_code=204)
async def delete_app(app_id: AppId, admin: Admin, request: Request) -> None:
    state = request.app.state
    await apps.delete_app(state.session_factory, app_id, admin.username, state.clock.now())


@router.post("/apps/{app_id}/developers")
async def add_developer(app_id: AppId, new: NewDeveloper, admin: Admin, request: Request) -> dict:
    state = request.app.state
    on_the_app = await developers.add_developer(
        state.session_factory,
        app_id=app_id,
        name=new.name,
        email=new.email,
        admin=admin.username,
        now=state.clock.now(),
    )
    return {"developers": on_the_app}


@router.post("/apps/{app_id}/developers/{developer_id}/remove")
async def remove_developer(
    app_id: AppId, developer_id: DeveloperId, seen: SeenKey, admin: Admin, request: Request
) -> dict:
    state = request.app.state
    still_on_it, new_key_made = await developers.remove_developer(
        state.session_factory, app_id, developer_id, seen.key_id, admin.username, state.clock.now()
    )
    # Never the key itself: seeing it is a look, which goes in the audit.
    return {"developers": still_on_it, "new_key_made": new_key_made}


@router.post("/developers/{developer_id}/email")
async def change_email(developer_id: DeveloperId, new: NewEmail, admin: Admin, request: Request) -> dict:
    state = request.app.state
    developer = await developers.change_email(
        state.session_factory, developer_id, new.email, admin.username, state.clock.now()
    )
    return {"id": developer.id, "name": developer.name, "email": developer.email}
