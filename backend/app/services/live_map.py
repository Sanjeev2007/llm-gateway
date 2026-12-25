"""What the Live map shows: the four tiles, the apps, the gateway and the providers over a timeframe."""
from datetime import datetime, timedelta

from sqlalchemy import ColumnElement, Row, Select, Subquery, and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app import models
from app.core.settings import Settings
from app.core.text import money_text
from app.services.ai_providers import describe_providers
from app.services.app_list import REQUEST_COUNTS, newest_months
from app.services.providers.base import Provider
from app.services.request_queries import TOOK, counted, took_ms

BUSIEST = 20  # how many apps the map draws, so that it stays readable with 1,000 of them
PARTS = 12  # the equal parts of a timeframe, for the small line on a tile


def _ranked(start: datetime, end: datetime, also: int | None) -> tuple[Subquery, ColumnElement[bool]]:
    """Every app that isn't deleted, with what it sent from `start` to `end` and its place: busiest first, then by
    name. And which of them the map draws: the 20 busiest, and the app `also`."""
    sent = (
        REQUEST_COUNTS.add_columns(counted("refused"), counted("failed"))
        .where(models.Request.created_at.between(start, end))
        .subquery()
    )
    requests = func.coalesce(sent.c.requests, 0)
    # Every app with its place, which is worked out before any is left out.
    ranked = (
        select(
            models.App.id,
            models.App.name,
            requests.label("requests"),
            func.coalesce(sent.c.refused, 0).label("refused"),
            func.coalesce(sent.c.failed, 0).label("failed"),
            func.row_number().over(order_by=(requests.desc(), func.lower(models.App.name))).label("place"),
        )
        .outerjoin(sent, sent.c.app_id == models.App.id)
        .where(~models.App.is_deleted)
        .subquery()
    )
    drawn = ranked.c.place <= BUSIEST
    return ranked, drawn if also is None else or_(drawn, ranked.c.id == also)


def is_other_busy_app(start: datetime, end: datetime, also: int | None) -> ColumnElement[bool]:
    """An app that the map's line "other busy apps" stands for: it sent something, and the map doesn't draw it.
    The Apps page lists them by this too, so that the two can't disagree."""
    ranked, drawn = _ranked(start, end, also)
    return models.App.id.in_(select(ranked.c.id).where(~drawn, ranked.c.requests > 0))


async def _apps(session: AsyncSession, start: datetime, end: datetime, also: int | None) -> dict:
    """"apps": the 20 that sent the most, busiest first and then by name, and before them the app `also`, whether or
    not it's one of the 20. "other_apps": every other one that sent something, busiest first, without its name.
    Deleted apps are in neither. It's one query however many apps there are."""
    ranked, drawn = _ranked(start, end, also)
    order = [ranked.c.place]
    if also is not None:
        # The added one comes first, so that it's seen beside the gateway without scrolling.
        order.insert(0, ranked.c.id != also)
    listed = select(ranked, drawn.label("drawn")).where(or_(drawn, ranked.c.requests > 0)).order_by(*order)
    rows = (await session.execute(listed)).mappings().all()
    numbers = ("id", "requests", "refused", "failed")
    return {
        "apps": [{field: row[field] for field in (*numbers, "name")} for row in rows if row["drawn"]],
        "other_apps": [{field: row[field] for field in numbers} for row in rows if not row["drawn"]],
    }


def _measured(group: ColumnElement, since: datetime, until: datetime) -> Select:
    """The requests that arrived from `since` to `until`, measured for each value of `group`, as "part"."""
    done = models.Request.status == "done"
    return (
        select(
            group.label("part"),
            func.count().label("requests"),
            counted("done"),
            counted("failed"),
            counted("refused"),
            func.count().filter(models.Request.gateway_key_id.is_(None)).label("unknown_key"),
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
    counts = {name: getattr(now, name) if now else 0 for name in ("requests", "refused", "unknown_key")}
    gateway = {"running": running, **counts}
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
    """How many tries at each provider answered, and how many failed. A try that's still running is in neither,
    and a provider that wasn't called isn't in it."""
    is_answered = and_(models.RequestAttempt.ended_at.is_not(None), ~models.RequestAttempt.is_failed)
    tries = await session.execute(
        select(
            models.AiProvider.name,
            func.count().filter(is_answered),
            func.count().filter(models.RequestAttempt.is_failed),
        )
        .join(models.RequestAttempt, models.RequestAttempt.ai_provider_id == models.AiProvider.id)
        .where(models.RequestAttempt.created_at.between(start, end))
        .group_by(models.AiProvider.name)
    )
    return {provider: {"answered": answered, "failed": failed} for provider, answered, failed in tries}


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
            provider | tries.get(provider["name"], {"answered": 0, "failed": 0})
            for provider in await describe_providers(session, settings, providers)
        ],
    }
