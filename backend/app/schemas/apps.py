"""What is sent to search apps, and to add or change an app and its developers."""
from typing import Annotated

from pydantic import AfterValidator, BaseModel
from pydantic_core import PydanticCustomError

from app.core.db import PositiveInteger
from app.core.errors import PROVIDER_LABELS
from app.core.search import Search
from app.schemas.budgets import PROVIDERS, ProviderBudget
from app.schemas.login import CleanName, Email


class AppSearch(BaseModel):
    """What the Apps page's search box asks. `after` is the id of the last app shown, for "Load more"."""

    search: Search = ""
    after: PositiveInteger | None = None


class ChangedLimits(BaseModel):
    """Only the limits that changed: one that's left out keeps its saved value."""

    requests_per_minute: PositiveInteger | None = None
    tokens_per_minute: PositiveInteger | None = None
    max_running: PositiveInteger | None = None


class NewDefaultModel(BaseModel):
    model: str


class NewDeveloper(BaseModel):
    name: CleanName
    email: Email


class NewName(BaseModel):
    name: CleanName


class NameToCheck(NewName):
    app_id: PositiveInteger | None = None  # the app being renamed, None for a new one


class NewEmail(BaseModel):
    email: Email


class SeenKey(BaseModel):
    key_id: int | None  # the app's working key as the admin saw it, None for none


def _check_any_developer(developers: list[NewDeveloper]) -> list[NewDeveloper]:
    if not developers:
        raise PydanticCustomError("no_developer", "an app needs at least one")
    return developers


def _check_every_provider(budgets: list[ProviderBudget]) -> list[ProviderBudget]:
    if sorted(budget.provider for budget in budgets) != sorted(PROVIDERS):
        names = ", ".join(PROVIDER_LABELS.values())
        raise PydanticCustomError("not_every_provider", f"each provider needs a monthly amount, once: {names}")
    return budgets


class NewApp(BaseModel):
    name: CleanName
    developers: Annotated[list[NewDeveloper], AfterValidator(_check_any_developer)]
    budgets: Annotated[list[ProviderBudget], AfterValidator(_check_every_provider)]
    requests_per_minute: PositiveInteger = 60
    tokens_per_minute: PositiveInteger = 60_000
    max_running: PositiveInteger = 5
