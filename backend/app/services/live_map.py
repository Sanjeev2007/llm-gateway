"""What the Live map shows: the apps, the gateway and the providers over a timeframe."""
from datetime import datetime

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app import models
from app.core.settings import Settings
from app.services.ai_providers import describe_providers
from app.services.providers.base import Provider

REFUSED = func.count().filter(models.Request.status == "refused")
BUSIEST = 20  # how many apps the map draws, so that it stays readable with 1,000 of them


async def _apps(session: AsyncSession, start: datetime, end: datetime, also: int | None) -> dict:
    """The 20 apps that sent the most, busiest first and then by name, and before them the app `also`, whether or
    not it's one of the 20. Deleted apps are never among them. "apps_not_shown" counts the others that aren't
    deleted. It's one query however many apps there are."""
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
    requests = func.coalesce(sent.c.requests, 0)
    # Every app with its place, and how many there are: both are worked out before any is left out.
    ranked = (
        select(
            models.App.id,
            models.App.name,
            func.coalesce(developers.c.count, 0).label("developers"),
            requests.label("requests"),
            func.coalesce(sent.c.refused, 0).label("refused"),
            func.row_number().over(order_by=(requests.desc(), func.lower(models.App.name))).label("place"),
            func.count().over().label("total"),
        )
        .outerjoin(developers, developers.c.app_id == models.App.id)
        .outerjoin(sent, sent.c.app_id == models.App.id)
        .where(~models.App.is_deleted)
        .subquery()
    )
    wanted = ranked.c.place <= BUSIEST
    order = [ranked.c.place]
    if also is not None:
        wanted = or_(wanted, ranked.c.id == also)
        # The added one comes first, so that it's seen beside the gateway without scrolling.
        order.insert(0, ranked.c.id != also)
    shown = select(ranked).where(wanted).order_by(*order)
    rows = (await session.execute(shown)).mappings().all()
    fields = ("id", "name", "developers", "requests", "refused")
    return {
        "apps": [{field: row[field] for field in fields} for row in rows],
        "apps_not_shown": rows[0]["total"] - len(rows) if rows else 0,
    }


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
    session: AsyncSession,
    settings: Settings,
    providers: dict[str, Provider],
    start: datetime,
    end: datetime,
    also: int | None,
) -> dict:
    """Counts what happened from `start` to `end`, both moments included."""
    tries = await _tries(session, start, end)
    return {
        **await _apps(session, start, end, also),
        "gateway": await _gateway(session, start, end),
        "providers": [
            provider | tries.get(provider["name"], {"requests": 0, "failed": 0})
            for provider in await describe_providers(session, settings, providers)
        ],
    }
