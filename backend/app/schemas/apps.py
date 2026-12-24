"""What is sent to add or change an app and its developers."""
from typing import Annotated

from pydantic import AfterValidator, BaseModel, Field
from pydantic_core import PydanticCustomError

from app.core.db import LARGEST_INTEGER
from app.core.errors import COMPANY_LABELS
from app.schemas.budgets import COMPANIES, CompanyBudget
from app.schemas.login import CleanName, Email

Limit = Annotated[int, Field(ge=1, le=LARGEST_INTEGER)]


class NewDeveloper(BaseModel):
    name: CleanName
    email: Email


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
