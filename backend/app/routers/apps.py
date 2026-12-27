"""Dashboard addresses that change apps and their developers."""
from fastapi import APIRouter, Request

from app.core.dashboard_errors import bad_request
from app.core.db import PositiveInteger
from app.schemas.apps import (
    ChangedLimits,
    NameToCheck,
    NewApp,
    NewDefaultModel,
    NewDeveloper,
    NewEmail,
    NewName,
    SeenKey,
)
from app.services import app_names, apps, developers
from app.services.app_lookup import AppId
from app.services.role_check import Admin

router = APIRouter()


@router.post("/apps")
async def add_app(new: NewApp, admin: Admin, request: Request) -> dict:
    state = request.app.state
    app = await apps.add_app(
        state.session_factory,
        name=new.name,
        limits={column: getattr(new, name) for name, (column, _) in apps.LIMITS.items()},
        developers=[(developer.name, developer.email) for developer in new.developers],
        amounts={budget.provider: (budget.monthly_amount, budget.alert_amount) for budget in new.budgets},
        default_model=state.settings.default_model,
        admin_id=admin.id,
        now=state.clock.now(),
    )
    return {"id": app.id, "name": app.name}


# The two checks ask what Save would say, while the admin types. They save nothing, and are a POST to keep
# what's typed out of the address. "Taken" is an answer here, not an error.
@router.post("/apps/check-name")
async def check_app_name(typed: NameToCheck, admin: Admin, request: Request) -> dict:
    async with request.app.state.session_factory() as session:
        return {"problem": await app_names.name_problem(session, typed.name, typed.app_id)}


@router.post("/developers/{developer_id}/check-email")
async def check_email(developer_id: PositiveInteger, typed: NewEmail, admin: Admin, request: Request) -> dict:
    async with request.app.state.session_factory() as session:
        return {"problem": await developers.email_problem(session, developer_id, typed.email)}


@router.post("/apps/{app_id}/rename")
async def rename_app(app_id: AppId, new: NewName, admin: Admin, request: Request) -> dict:
    state = request.app.state
    app = await apps.rename_app(state.session_factory, app_id, new.name, admin.id, state.clock.now())
    return {"id": app.id, "name": app.name}


@router.post("/apps/{app_id}/limits")
async def set_limits(app_id: AppId, changed: ChangedLimits, admin: Admin, request: Request) -> dict:
    state = request.app.state
    return await apps.set_limits(
        state.session_factory, app_id, changed.model_dump(exclude_none=True), admin.id, state.clock.now()
    )


@router.get("/models")
async def list_models(request: Request) -> dict:
    """The models an app can have as its default: those of the settings file."""
    settings = request.app.state.settings
    models = [{"name": model.name, "provider": model.provider} for model in settings.models.values()]
    return {"models": models, "default": settings.default_model}


@router.post("/apps/{app_id}/default-model")
async def set_default_model(app_id: AppId, new: NewDefaultModel, admin: Admin, request: Request) -> dict:
    state = request.app.state
    if new.model not in state.settings.models:
        raise bad_request("There is no such model")
    model = await apps.set_default_model(state.session_factory, app_id, new.model, admin.id, state.clock.now())
    return {"default_model": model}


@router.post("/apps/{app_id}/delete", status_code=204)
async def delete_app(app_id: AppId, admin: Admin, request: Request) -> None:
    state = request.app.state
    await apps.delete_app(state.session_factory, app_id, admin.id, state.clock.now())


@router.post("/apps/{app_id}/developers")
async def add_developer(app_id: AppId, new: NewDeveloper, admin: Admin, request: Request) -> dict:
    state = request.app.state
    on_the_app = await developers.add_developer(
        state.session_factory,
        app_id=app_id,
        name=new.name,
        email=new.email,
        admin_id=admin.id,
        now=state.clock.now(),
    )
    return {"developers": on_the_app}


@router.post("/apps/{app_id}/developers/{developer_id}/remove")
async def remove_developer(
    app_id: AppId, developer_id: PositiveInteger, seen: SeenKey, admin: Admin, request: Request
) -> dict:
    state = request.app.state
    still_on_it, new_key_made = await developers.remove_developer(
        state.session_factory, app_id, developer_id, seen.key_id, admin.id, state.clock.now()
    )
    # Never the key itself: seeing it is a look, which goes in the audit.
    return {"developers": still_on_it, "new_key_made": new_key_made}


@router.post("/developers/{developer_id}/email")
async def change_email(developer_id: PositiveInteger, new: NewEmail, admin: Admin, request: Request) -> dict:
    state = request.app.state
    developer = await developers.change_email(
        state.session_factory, developer_id, new.email, admin.id, state.clock.now()
    )
    return developers.describe_developer(developer)
