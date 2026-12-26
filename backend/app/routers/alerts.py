"""Dashboard address for the notification center."""
from fastapi import APIRouter, Depends

from app.services.role_check import approved_without_using

# Not in main.py's dashboard, whose role check moves the login's "last used": every open tab asks this again and again.
router = APIRouter(prefix="/api", dependencies=[Depends(approved_without_using)])


@router.get("/alerts")
async def current_alerts() -> dict:
    return {"alerts": [], "more": 0}
