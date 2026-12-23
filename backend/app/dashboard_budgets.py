"""Dashboard addresses that change an app's budgets."""
from fastapi import APIRouter

router = APIRouter(prefix="/apps/{app_id}/budgets")
