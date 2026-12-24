"""What the Live map shows: the four tiles, the apps, the gateway and the providers over a timeframe."""
from datetime import datetime, timedelta

from sqlalchemy import ColumnElement, Row, Select, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app import models
from app.core.settings import Settings
from app.core.text import money_text
from app.services.ai_providers import describe_providers
from app.services.app_list import newest_months
from app.services.providers.base import Provider
from app.services.request_queries import TOOK, took_ms

REFUSED = func.count().filter(models.Request.status == "refused")
BUSIEST = 20  # how many apps the map draws, so that it stays readable with 1,000 of them
PARTS = 12  # the equal parts of a timeframe, for the small line on a tile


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


def _measured(group: ColumnElement, since: datetime, until: datetime) -> Select:
    """The requests that arrived from `since` to `until`, measured for each value of `group`, as "part"."""
    done = models.Request.status == "done"
    return (
        select(
            group.label("part"),
            func.count().label("requests"),
            func.count().filter(done).label("done"),
            func.count().filter(models.Request.status == "failed").label("failed"),
            REFUSED.label("refused"),
            # The reply time of the answered ones only.
            func.percentile_cont(0.95).within_group(TOOK).filter(done).label("p95"),
            func.percentile_cont(0.5).within_group(TOOK).filter(done).label("median"),
        )
        .where(models.Request.created_at.between(since, until))
        .group_by("part")
    )


# A tile's three measures of what _measured found. None: nothing to say, as also when it found no request.
def _per_minute(measured: Row | None, length: timedelta) -> float | None:
    return measured.requests / (length / timedelta(minutes=1)) if measured else None


def _answered(measured: Row | None) -> float | None:
    """From 0 to 1. A request that's still running counts neither way."""
    over = measured.done + measured.failed + measured.refused if measured else 0
    return measured.done / over if over else None


def _p95_ms(measured: Row | None) -> int | None:
    return took_ms(measured.p95) if measured else None


def _traffic_tiles(now: Row | None, before: Row | None, parts: dict[int, Row], length: timedelta) -> dict:
    """The three tiles that follow the timeframe: "now" against the period before, and the parts of "now"."""
    trend = [parts.get(part) for part in range(1, PARTS + 1)]
    answered, p95 = _answered(now), _p95_ms(now)
    return {
        "requests_per_minute": now
        and {
            "value": _per_minute(now, length),
            "before": _per_minute(before, length),
            # A part without requests had none a minute, which is a number of its own.
            "trend": [_per_minute(part, length / PARTS) or 0 for part in trend],
        },
        "answered": None
        if answered is None
        else {
            "value": answered,
            "before": _answered(before),
            "refused": now.refused,
            "failed": now.failed,
            "trend": [_answered(part) for part in trend],
        },
        "reply_time": None
        if p95 is None
        else {
            "p95_ms": p95,
            "before_p95_ms": _p95_ms(before),
            "median_ms": took_ms(now.median),
            "trend": [_p95_ms(part) for part in trend],
        },
    }


async def _traffic(session: AsyncSession, start: datetime, end: datetime) -> tuple[dict, dict]:
    """The gateway's card and the tiles that follow the timeframe. Both count everything that arrived, so also the
    requests of made-up keys and of deleted apps."""
    length = end - start
    # "The period before" is just as long and ends where this one starts, so both are read in one go: the rows
    # are the one from `start` on (True) and the one before it (False).
    periods = await session.execute(_measured(models.Request.created_at >= start, start - length, end))
    periods = {row.part: row for row in periods}
    # 1 to 12. The very last moment would make a 13th.
    part = func.least(
        func.width_bucket(func.extract("epoch", models.Request.created_at), start.timestamp(), end.timestamp(), PARTS),
        PARTS,
    )
    parts = {row.part: row for row in await session.execute(_measured(part, start, end))}
    now = periods.get(True)
    # How many wait for their answer now, whenever they arrived.
    running = await session.scalar(select(func.count()).where(models.Request.status == "started"))
    gateway = {"running": running, "requests": now.requests if now else 0, "refused": now.refused if now else 0}
    return gateway, _traffic_tiles(now, periods.get(False), parts, length)


async def _spent(session: AsyncSession) -> dict:
    """The Apps page's "Spent this month", added up over the apps that aren't deleted, and their monthly budgets.
    A deleted app gets no top-up any more, so its last month would be counted for ever."""
    months = newest_months().join(models.App, models.App.id == models.Budget.app_id)
    months = months.where(~models.App.is_deleted).subquery()
    amount, budget = (
        await session.execute(
            select(
                func.coalesce(func.sum(months.c.spent_amount), 0), func.coalesce(func.sum(months.c.monthly_amount), 0)
            )
        )
    ).one()
    return {"amount": money_text(amount), "budget": money_text(budget)}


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
    """Counts what happened from `start` to `end`, both moments included. "Spent this month" doesn't follow them."""
    tries = await _tries(session, start, end)
    gateway, tiles = await _traffic(session, start, end)
    return {
        "price_list": settings.price_list,
        "tiles": tiles | {"spent": await _spent(session)},
        **await _apps(session, start, end, also),
        "gateway": gateway,
        "providers": [
            provider | tries.get(provider["name"], {"requests": 0, "failed": 0})
            for provider in await describe_providers(session, settings, providers)
        ],
    }
