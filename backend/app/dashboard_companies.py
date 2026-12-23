"""Dashboard addresses for the Companies page."""
from typing import Literal

from fastapi import APIRouter, Request
from pydantic import BaseModel

from app.audit import add_audit_record
from app.providers.northwind import MODES, mode_words
from app.role_check import Admin

router = APIRouter(prefix="/companies")


class ModeChange(BaseModel):
    mode: Literal[MODES]


@router.put("/northwind/mode")
async def set_fake_mode(change: ModeChange, admin: Admin, request: Request) -> dict[str, str]:
    state = request.app.state
    fake = state.providers["northwind"]
    async with fake.changing_mode:
        if change.mode != fake.mode:
            async with state.session_factory() as session, session.begin():
                add_audit_record(
                    session,
                    who=admin.username,
                    what="fake mode changed",
                    company="northwind",
                    old_value=mode_words(fake.mode),
                    new_value=mode_words(change.mode),
                    when=state.clock.now(),
                )
            # Only now: the mode is kept in memory, so it mustn't change if the record couldn't be saved.
            fake.mode = change.mode
    return {"mode": change.mode}
