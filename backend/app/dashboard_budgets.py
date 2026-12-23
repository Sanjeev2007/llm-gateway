"""Dashboard addresses that change an app's budgets."""
from typing import Annotated, Literal

from fastapi import APIRouter, Request
from pydantic import AfterValidator, BaseModel
from pydantic_core import PydanticCustomError

from app import app_budgets
from app.app_lookup import AppId
from app.dashboard_apps import COMPANIES, Amount
from app.role_check import Admin
from app.text import money_text

router = APIRouter(prefix="/apps/{app_id}/budgets")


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


@router.post("")
async def set_budgets(app_id: AppId, changed: ChangedBudgets, admin: Admin, request: Request) -> dict:
    state = request.app.state
    saved = await app_budgets.set_budgets(
        state.session_factory,
        app_id,
        {
            change.company: (
                change.monthly_amount,
                change.alert_amount if "alert_amount" in change.model_fields_set else app_budgets.KEEP,
            )
            for change in changed.budgets
        },
        admin.username,
        state.clock.now(),
    )
    return {
        "budgets": [
            {"company": company, "monthly_amount": money_text(monthly_amount), "alert_amount": money_text(alert_amount)}
            for company, (monthly_amount, alert_amount) in saved.items()
        ]
    }
