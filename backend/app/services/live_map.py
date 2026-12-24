"""What the Live map shows: the apps, the gateway and the providers over a timeframe."""
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app import models
from app.core.settings import Settings
from app.services.ai_providers import describe_providers
from app.services.providers.base import Provider

REFUSED = func.count().filter(models.Request.status == "refused")


async def _apps(session: AsyncSession, start: datetime, end: datetime) -> list[dict]:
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
        .where(models.Request.created_at.between(start, end))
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


async def _gateway(session: AsyncSession, start: datetime, end: datetime) -> dict:
    """Everything that arrived, so also the requests of made-up keys and of deleted apps. "running" is how many
    wait for their answer now, whenever they arrived."""
    arrived = models.Request.created_at.between(start, end)
    requests, refused = (await session.execute(select(func.count(), REFUSED).where(arrived))).one()
    running = await session.scalar(select(func.count()).where(models.Request.status == "started"))
    return {"running": running, "requests": requests, "refused": refused}


async def _tries(session: AsyncSession, start: datetime, end: datetime) -> dict[str, dict]:
    """How often each provider was called, and how often that failed. One that wasn't called isn't in it."""
    tries = await session.execute(
        select(models.AiProvider.name, func.count(), func.count().filter(models.RequestAttempt.is_failed))
        .join(models.RequestAttempt, models.RequestAttempt.ai_provider_id == models.AiProvider.id)
        .where(models.RequestAttempt.created_at.between(start, end))
        .group_by(models.AiProvider.name)
    )
    return {provider: {"requests": requests, "failed": failed} for provider, requests, failed in tries}


async def describe_live_map(
    session: AsyncSession, settings: Settings, providers: dict[str, Provider], start: datetime, end: datetime
) -> dict:
    """Counts what happened from `start` to `end`, both moments included."""
    tries = await _tries(session, start, end)
    return {
        "apps": await _apps(session, start, end),
        "gateway": await _gateway(session, start, end),
        "providers": [
            provider | tries.get(provider["name"], {"requests": 0, "failed": 0})
            for provider in await describe_providers(session, settings, providers)
        ],
    }
