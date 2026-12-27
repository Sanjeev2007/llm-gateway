"""Dashboard address for the notification center."""
from typing import Annotated

from fastapi import APIRouter, Depends, Request

from app.models import DashboardUser
from app.services.alerts import list_alerts
from app.services.role_check import approved_without_using

# Not in main.py's dashboard, whose role check moves the login's "last used": every open tab asks this again and again.
router = APIRouter(prefix="/api", dependencies=[Depends(approved_without_using)])


@router.get("/alerts")
async def current_alerts(
    request: Request, person: Annotated[DashboardUser, Depends(approved_without_using)]
) -> dict:
    state = request.app.state
    return await list_alerts(
        state.session_factory, state.clock.today(), state.clock.now(), for_admin=person.role == "admin"
    )
