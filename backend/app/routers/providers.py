"""Dashboard addresses for the Providers page."""
from fastapi import APIRouter, Request

from app.core.settings import FAKE_PROVIDER
from app.models import provider_id
from app.schemas.providers import ModeChange
from app.services.ai_providers import describe_provider, describe_providers
from app.services.audit import add_audit_record
from app.services.outages import set_provider_down
from app.services.providers.northwind import mode_words
from app.services.role_check import Admin

router = APIRouter(prefix="/providers")


@router.get("")
async def list_providers(request: Request) -> dict:
    state = request.app.state
    async with state.session_factory() as session:
        return {"providers": await describe_providers(session, state.settings, state.providers)}


async def _switch(request: Request, name: str, down: bool, admin_id: int) -> dict:
    state = request.app.state
    await set_provider_down(state.session_factory, name, down, admin_id, state.clock)
    return describe_provider(state.settings, state.providers, name, down)


@router.post("/{name}/down")
async def mark_down(name: str, admin: Admin, request: Request) -> dict:
    return await _switch(request, name, True, admin.id)


@router.post("/{name}/up")
async def mark_up(name: str, admin: Admin, request: Request) -> dict:
    return await _switch(request, name, False, admin.id)


@router.put("/northwind/mode")
async def set_fake_mode(change: ModeChange, admin: Admin, request: Request) -> dict[str, str]:
    state = request.app.state
    fake = state.providers[FAKE_PROVIDER]
    async with fake.changing_mode:
        if change.mode != fake.mode:
            async with state.session_factory() as session, session.begin():
                add_audit_record(
                    session,
                    done_by_id=admin.id,
                    action="fake_mode_changed",
                    ai_provider_id=provider_id(FAKE_PROVIDER),
                    old_value=mode_words(fake.mode),
                    new_value=mode_words(change.mode),
                    when=state.clock.now(),
                )
            # Only now: the mode is kept in memory, so it mustn't change if the record couldn't be saved.
            fake.mode = change.mode
    return {"mode": change.mode}
