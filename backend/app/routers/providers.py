"""Dashboard addresses for the Providers page."""
from fastapi import APIRouter, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import PROVIDER_LABELS, provider_label
from app.core.settings import FAKE_PROVIDER
from app.schemas.providers import ModeChange
from app.services.audit import add_audit_record
from app.services.outages import providers_down, set_provider_down
from app.services.providers.northwind import mode_words
from app.services.role_check import Admin

router = APIRouter(prefix="/providers")


def _describe(request: Request, name: str, is_down: bool) -> dict:
    state = request.app.state
    return {
        "name": name,
        "label": provider_label(name),
        "is_down": is_down,
        "models": [model.name for model in state.settings.models.values() if model.provider == name],
        "mode": state.providers[name].mode if name == FAKE_PROVIDER else None,
    }


async def describe_providers(request: Request, session: AsyncSession) -> list[dict]:
    """Every provider as the Providers page and the Live map show it."""
    down = await providers_down(session)
    # The labels are in the pages' order: OpenAI, Anthropic, Northwind AI.
    return [_describe(request, name, down[name]) for name in PROVIDER_LABELS if name in down]


@router.get("")
async def list_providers(request: Request) -> dict:
    async with request.app.state.session_factory() as session:
        return {"providers": await describe_providers(request, session)}


async def _switch(request: Request, name: str, down: bool, admin: str) -> dict:
    state = request.app.state
    await set_provider_down(state.session_factory, name, down, admin, state.clock)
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
    fake = state.providers[FAKE_PROVIDER]
    async with fake.changing_mode:
        if change.mode != fake.mode:
            async with state.session_factory() as session, session.begin():
                add_audit_record(
                    session,
                    who=admin.username,
                    what="fake mode changed",
                    company=FAKE_PROVIDER,
                    old_value=mode_words(fake.mode),
                    new_value=mode_words(change.mode),
                    when=state.clock.now(),
                )
            # Only now: the mode is kept in memory, so it mustn't change if the record couldn't be saved.
            fake.mode = change.mode
    return {"mode": change.mode}
