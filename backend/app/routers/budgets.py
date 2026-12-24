"""Dashboard addresses that change an app's budgets."""
from fastapi import APIRouter, Request

from app.core.text import money_text
from app.schemas.budgets import ChangedBudgets
from app.services import app_budgets
from app.services.app_lookup import AppId
from app.services.role_check import Admin

router = APIRouter(prefix="/apps/{app_id}/budgets")


@router.post("")
async def set_budgets(app_id: AppId, changed: ChangedBudgets, admin: Admin, request: Request) -> dict:
    state = request.app.state
    saved = await app_budgets.set_budgets(
        state.session_factory,
        app_id,
        {
            change.provider: (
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
            {
                "provider": provider,
                "monthly_amount": money_text(monthly_amount),
                "alert_amount": money_text(alert_amount),
            }
            for provider, (monthly_amount, alert_amount) in saved.items()
        ]
    }
