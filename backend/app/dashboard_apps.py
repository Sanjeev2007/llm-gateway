"""Dashboard addresses that change apps and their developers."""
from decimal import Decimal
import re
from typing import Annotated, Literal

from fastapi import APIRouter, Path, Request
from pydantic import AfterValidator, BaseModel, BeforeValidator, Field
from pydantic_core import PydanticCustomError

from app import apps, developers
from app.app_lookup import AppId
from app.dashboard_login import CleanName, Email
from app.errors import COMPANY_LABELS
from app.role_check import Admin

router = APIRouter()

COMPANIES = tuple(COMPANY_LABELS)
MAX_AMOUNT = 1_000_000
LARGEST_INTEGER = 2**31 - 1  # what the database's integer can hold


def _read_amount(value: object) -> Decimal:
    if isinstance(value, str) and re.fullmatch(r"[0-9]{1,7}(\.[0-9]{1,2})?", value) and Decimal(value) <= MAX_AMOUNT:
        return Decimal(value)
    raise PydanticCustomError(
        "not_an_amount", f"must be dollars from 0 to {MAX_AMOUNT:,}, with at most 2 decimals, like 50.00"
    )


# Money travels as a text, so that no decimal is lost on the way.
Amount = Annotated[Decimal, BeforeValidator(_read_amount)]
Limit = Annotated[int, Field(ge=1, le=LARGEST_INTEGER)]
DeveloperId = Annotated[int, Path(ge=1, le=LARGEST_INTEGER)]


class NewDeveloper(BaseModel):
    name: CleanName
    email: Email


class CompanyBudget(BaseModel):
    company: Literal[COMPANIES]
    monthly_amount: Amount
    alert_amount: Amount | None


class NewName(BaseModel):
    name: CleanName


class NewEmail(BaseModel):
    email: Email


class SeenKey(BaseModel):
    key_id: int | None  # the app's working key as the admin saw it, None for none


def _check_any_developer(developers: list[NewDeveloper]) -> list[NewDeveloper]:
    if not developers:
        raise PydanticCustomError("no_developer", "an app needs at least one")
    return developers


def _check_every_company(budgets: list[CompanyBudget]) -> list[CompanyBudget]:
    if sorted(budget.company for budget in budgets) != sorted(COMPANIES):
        names = ", ".join(COMPANY_LABELS.values())
        raise PydanticCustomError("not_every_company", f"each company needs a monthly amount, once: {names}")
    return budgets


class NewApp(BaseModel):
    name: CleanName
    developers: Annotated[list[NewDeveloper], AfterValidator(_check_any_developer)]
    budgets: Annotated[list[CompanyBudget], AfterValidator(_check_every_company)]
    requests_per_minute: Limit = 60
    tokens_per_minute: Limit = 60_000
    max_running: Limit = 5


@router.post("/apps")
async def add_app(new: NewApp, admin: Admin, request: Request) -> dict:
    state = request.app.state
    app = await apps.add_app(
        state.session_factory,
        name=new.name,
        limits=new.model_dump(include={"requests_per_minute", "tokens_per_minute", "max_running"}),
        developers=[(developer.name, developer.email) for developer in new.developers],
        amounts={budget.company: (budget.monthly_amount, budget.alert_amount) for budget in new.budgets},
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
