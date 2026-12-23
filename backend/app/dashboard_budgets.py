"""Dashboard addresses that change an app's budgets."""
from typing import Annotated

from fastapi import APIRouter, Request
from pydantic import AfterValidator, BaseModel
from pydantic_core import PydanticCustomError

from app import budgets
from app.app_lookup import AppId
from app.dashboard_apps import CompanyBudget
from app.role_check import Admin
from app.text import money_text

router = APIRouter(prefix="/apps/{app_id}/budgets")


def _check_companies(changed: list[CompanyBudget]) -> list[CompanyBudget]:
    if not changed:
        raise PydanticCustomError("no_company", "at least one company is needed")
    if len({budget.company for budget in changed}) < len(changed):
        raise PydanticCustomError("same_company", "the same company is there twice")
    return changed


class ChangedBudgets(BaseModel):
    budgets: Annotated[list[CompanyBudget], AfterValidator(_check_companies)]


@router.post("")
async def set_budgets(app_id: AppId, changed: ChangedBudgets, admin: Admin, request: Request) -> dict:
    state = request.app.state
    await budgets.set_budgets(
        state.session_factory,
        app_id,
        {budget.company: (budget.monthly_amount, budget.alert_amount) for budget in changed.budgets},
        admin.username,
        state.clock.now(),
    )
    return {
        "budgets": [
            {
                "company": budget.company,
                "monthly_amount": money_text(budget.monthly_amount),
                "alert_amount": money_text(budget.alert_amount),
            }
            for budget in changed.budgets
        ]
    }
