"""An app's budgets as they're sent, for a new app and for a change."""
from decimal import Decimal
import re
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, BeforeValidator
from pydantic_core import PydanticCustomError

from app.core.errors import COMPANY_LABELS

COMPANIES = tuple(COMPANY_LABELS)
MAX_AMOUNT = 1_000_000


def _read_amount(value: object) -> Decimal:
    if isinstance(value, str) and re.fullmatch(r"[0-9]{1,7}(\.[0-9]{1,2})?", value) and Decimal(value) <= MAX_AMOUNT:
        return Decimal(value)
    raise PydanticCustomError(
        "not_an_amount", f"must be dollars from 0 to {MAX_AMOUNT:,}, with at most 2 decimals, like 50.00"
    )


# Money travels as a text, so that no decimal is lost on the way.
Amount = Annotated[Decimal, BeforeValidator(_read_amount)]


class CompanyBudget(BaseModel):
    company: Literal[COMPANIES]
    monthly_amount: Amount
    alert_amount: Amount | None


class BudgetChange(BaseModel):
    """One company's budget as the admin changed it: a field that's left out keeps its saved value."""

    company: Literal[COMPANIES]
    monthly_amount: Amount = None
    alert_amount: Amount | None = None  # sent as null: no alert


def _check_companies(changed: list[BudgetChange]) -> list[BudgetChange]:
    if not changed:
        raise PydanticCustomError("no_company", "at least one company is needed")
    if len({budget.company for budget in changed}) < len(changed):
        raise PydanticCustomError("same_company", "the same company is there twice")
    return changed


class ChangedBudgets(BaseModel):
    budgets: Annotated[list[BudgetChange], AfterValidator(_check_companies)]
