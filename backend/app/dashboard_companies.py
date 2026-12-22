"""Dashboard addresses for the Companies page."""
from typing import Literal

from fastapi import APIRouter, Request
from pydantic import BaseModel

from app.providers.northwind import MODES

router = APIRouter(prefix="/api/companies")


class ModeChange(BaseModel):
    mode: Literal[MODES]


@router.put("/northwind/mode")
async def set_fake_mode(change: ModeChange, request: Request) -> dict[str, str]:
    request.app.state.providers["northwind"].mode = change.mode
    return {"mode": change.mode}
