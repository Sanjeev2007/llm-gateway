"""Dashboard addresses for the Companies page."""
from typing import Literal

from fastapi import APIRouter, Request
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.audit import add_audit_record
from app.errors import COMPANY_LABELS, company_label
from app.outages import companies_down, set_company_down
from app.providers.northwind import MODES, mode_words
from app.role_check import Admin
from app.settings import FAKE_COMPANY

router = APIRouter(prefix="/companies")


class ModeChange(BaseModel):
    mode: Literal[MODES]


def _describe(request: Request, name: str, is_down: bool) -> dict:
    state = request.app.state
    return {
        "name": name,
        "label": company_label(name),
        "is_down": is_down,
        "models": [model.name for model in state.settings.models.values() if model.company == name],
        "mode": state.providers[name].mode if name == FAKE_COMPANY else None,
    }


async def describe_companies(request: Request, session: AsyncSession) -> list[dict]:
    """Every company as the Companies page and the Live map show it."""
    down = await companies_down(session)
    # The labels are in the pages' order: OpenAI, Anthropic, Northwind AI.
    return [_describe(request, name, down[name]) for name in COMPANY_LABELS if name in down]


@router.get("")
async def list_companies(request: Request) -> dict:
    async with request.app.state.session_factory() as session:
        return {"companies": await describe_companies(request, session)}


async def _switch(request: Request, name: str, down: bool, admin: str) -> dict:
    state = request.app.state
    await set_company_down(state.session_factory, name, down, admin, state.clock)
    return _describe(request, name, down)


@router.post("/{name}/down")
async def mark_down(name: str, admin: Admin, request: Request) -> dict:
    return await _switch(request, name, True, admin.username)


@router.post("/{name}/up")
async def mark_up(name: str, admin: Admin, request: Request) -> dict:
    return await _switch(request, name, False, admin.username)


@router.put("/northwind/mode")
async def set_fake_mode(change: ModeChange, admin: Admin, request: Request) -> dict[str, str]:
    state = request.app.state
    fake = state.providers[FAKE_COMPANY]
    async with fake.changing_mode:
        if change.mode != fake.mode:
            async with state.session_factory() as session, session.begin():
                add_audit_record(
                    session,
                    who=admin.username,
                    what="fake mode changed",
                    company=FAKE_COMPANY,
                    old_value=mode_words(fake.mode),
                    new_value=mode_words(change.mode),
                    when=state.clock.now(),
                )
            # Only now: the mode is kept in memory, so it mustn't change if the record couldn't be saved.
            fake.mode = change.mode
    return {"mode": change.mode}
