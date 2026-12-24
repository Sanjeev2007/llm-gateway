"""Dashboard address for the Live map: the apps, the gateway and the providers over the last hour."""
from datetime import datetime, timedelta

from fastapi import APIRouter, Request
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app import models
from app.services.ai_providers import describe_providers

router = APIRouter()

SHOWS_LAST = timedelta(hours=1)
REFUSED = func.count().filter(models.Request.status == "refused")


async def _apps(session: AsyncSession, since: datetime) -> list[dict]:
    """Every app that isn't deleted, by name, with what it sent. The same query however many apps there are."""
    developers = (
        select(models.AppDeveloper.app_id, func.count().label("count"))
        .group_by(models.AppDeveloper.app_id)
        .subquery()
    )
    # Through all of an app's keys, cancelled ones too.
    sent = (
        select(models.GatewayKey.app_id, func.count().label("requests"), REFUSED.label("refused"))
        .join(models.Request, models.Request.gateway_key_id == models.GatewayKey.id)
        .where(models.Request.created_at >= since)
        .group_by(models.GatewayKey.app_id)
        .subquery()
    )
    apps = await session.execute(
        select(
            models.App.id,
            models.App.name,
            func.coalesce(developers.c.count, 0).label("developers"),
            func.coalesce(sent.c.requests, 0).label("requests"),
            func.coalesce(sent.c.refused, 0).label("refused"),
        )
        .outerjoin(developers, developers.c.app_id == models.App.id)
        .outerjoin(sent, sent.c.app_id == models.App.id)
        .where(~models.App.is_deleted)
        .order_by(func.lower(models.App.name))
    )
    return [dict(app) for app in apps.mappings()]


async def _gateway(session: AsyncSession, since: datetime) -> dict:
    """Everything that arrived, so also the requests of made-up keys and of deleted apps."""
    requests, refused = (
        await session.execute(select(func.count(), REFUSED).where(models.Request.created_at >= since))
    ).one()
    running = await session.scalar(select(func.count()).where(models.Request.status == "started"))
    return {"running": running, "requests": requests, "refused": refused}


async def _tries(session: AsyncSession, since: datetime) -> dict[str, dict]:
    """How often each provider was called, and how often that failed. One that wasn't called isn't in it."""
    tries = await session.execute(
        select(models.AiProvider.name, func.count(), func.count().filter(models.RequestAttempt.is_failed))
        .join(models.RequestAttempt, models.RequestAttempt.ai_provider_id == models.AiProvider.id)
        .where(models.RequestAttempt.created_at >= since)
        .group_by(models.AiProvider.name)
    )
    return {provider: {"requests": requests, "failed": failed} for provider, requests, failed in tries}


@router.get("/live-map")
async def live_map(request: Request) -> dict:
    state = request.app.state
    since = state.clock.now() - SHOWS_LAST
    async with state.session_factory() as session:
        tries = await _tries(session, since)
        return {
            "apps": await _apps(session, since),
            "gateway": await _gateway(session, since),
            "providers": [
                provider | tries.get(provider["name"], {"requests": 0, "failed": 0})
                for provider in await describe_providers(session, state.settings, state.providers)
            ],
        }
