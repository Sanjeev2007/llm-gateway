"""Dashboard addresses for an app's key: create, show and cancel."""
from fastapi import APIRouter

router = APIRouter(prefix="/apps/{app_id}/key")
