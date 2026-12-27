"""What the Live map shows: the four tiles, the apps, the gateway and the providers over a timeframe."""
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Literal

from sqlalchemy import CTE, ColumnElement, Row, Select, Subquery, and_, func, or_, select
from sqlalchemy.dialects.postgresql import distinct_on
from sqlalchemy.ext.asyncio import AsyncSession

from app import models
from app.core.db import read_dict
from app.core.errors import LIMIT_REASONS, PROVIDER_LABELS, budget_reasons
from app.core.settings import DEMO_PRICE_LIST, Settings
from app.core.text import money_text
from app.services.ai_providers import describe_providers
from app.services.app_list import REQUEST_COUNTS, newest_months
from app.services.provider_health import WAS_CUT_OFF, provider_states, states_since
from app.services.providers.base import Provider
from app.services.request_queries import TOOK, counted, took_ms, tried_at, tries_at

BIGGEST = 20  # how many apps the map draws, so that it stays readable with 1,000 of them
BLOCKED_WITHIN = timedelta(minutes=5)
MOST_JOINING = 10  # how many blocked apps join the biggest ones
PARTS = 12  # the equal parts of a timeframe, for the small line on a tile


# What the thickness of a band stands for.
Measure = Literal["budget", "spent", "requests"]


@dataclass(frozen=True)
class MapView:
    """Which Live map it is. The Apps page needs it too, for the apps that this map doesn't draw."""

    start: datetime
    end: datetime
    measure: Measure
    price_list: str
    also: int | None  # an app to draw beside the 20 biggest
    provider: str | None  # none: all of them
    now: datetime  # the timeframe may have ended long ago, and "blocked" is about now
    model: str | None = None  # one of the provider's. Budgets and blocks are the provider's: a model has none


def _went_there(view: MapView) -> list[ColumnElement[bool]]:
    """With a provider or a model only the requests that went there. Refused ones mostly went to none."""
    return [tried_at(view.provider, view.model)] if view.provider or view.model else []


def _money(view: MapView) -> Subquery | None:
    """The money that this map's bands stand for, in parts that each belong to an app and a provider. The monthly
    budgets of apps that aren't deleted, whatever the timeframe, or what the tries of the timeframe's requests cost.
    With a provider only its part. None for a map of requests."""
    if view.measure == "budget":
        money = (
            select(models.Budget.app_id, models.Budget.ai_provider_id, models.Budget.monthly_amount.label("amount"))
            .join(models.App, models.App.id == models.Budget.app_id)
            .where(~models.App.is_deleted)
        )
        if view.provider:
            money = money.where(models.Budget.ai_provider_id == models.provider_id(view.provider))
    elif view.measure == "spent":
        tries = models.RequestAttempt
        cost = tries.demo_cost if view.price_list == DEMO_PRICE_LIST else tries.real_cost
        money = (
            select(models.GatewayKey.app_id, tries.ai_provider_id, cost.label("amount"))
            .join(models.Request, models.Request.id == tries.request_id)
            .outerjoin(models.GatewayKey, models.GatewayKey.id == models.Request.gateway_key_id)
            .where(
                models.Request.created_at.between(view.start, view.end),
                cost.is_not(None),
                *tries_at(tries, view.provider, view.model),
            )
        )
    else:
        return None
    return money.subquery()


def blocked_apps(now: datetime, provider: str | None = None) -> Select:
    """The apps that are blocked now, each with the "reason" and when it was "refused_at": in the last 5 minutes a
    request was refused for its budget or a limit, and none got through since. One that's still running got through. A
    refusal for another reason says nothing about it, so it's left out.

    With a provider only those that can't get to it: a budget is for one provider, and a limit is for them all."""
    reasons = [*LIMIT_REASONS]
    for name in [provider] if provider else PROVIDER_LABELS:
        reasons += budget_reasons(name)
    newest = (
        select(
            models.GatewayKey.app_id,
            models.Request.status,
            models.Request.status_reason.label("reason"),
            models.Request.created_at.label("refused_at"),
        )
        .ext(distinct_on(models.GatewayKey.app_id))
        .join(models.GatewayKey, models.GatewayKey.id == models.Request.gateway_key_id)
        .join(models.App, models.App.id == models.GatewayKey.app_id)
        .where(
            models.Request.created_at >= now - BLOCKED_WITHIN,
            ~models.App.is_deleted,
            or_(models.Request.status != "refused", models.Request.status_reason.in_(reasons)),
        )
        .order_by(models.GatewayKey.app_id, models.Request.created_at.desc(), models.Request.id.desc())
        .subquery()
    )
    # By the status: a request that failed because its backup had no budget has the same reason.
    return select(newest.c.app_id, newest.c.reason, newest.c.refused_at).where(newest.c.status == "refused")


def _ranked(view: MapView) -> tuple[CTE, ColumnElement[bool]]:
    """Every app that isn't deleted, with what it sent, its money, why it's blocked and its place: by what the map
    measures, the biggest first, then by name. And which of them the map draws: the 20 biggest, the added one, and the
    newest blocked ones of the others. With a provider none of the 20 is there without a part of it."""
    sent = (
        REQUEST_COUNTS.add_columns(counted("refused"), counted("failed"))
        .where(models.Request.created_at.between(view.start, view.end), *_went_there(view))
        .subquery()
    )
    blocked = blocked_apps(view.now, view.provider).subquery()
    requests = func.coalesce(sent.c.requests, 0)
    apps = (
        select(
            models.App.id,
            models.App.name,
            requests.label("requests"),
            func.coalesce(sent.c.refused, 0).label("refused"),
            func.coalesce(sent.c.failed, 0).label("failed"),
            blocked.c.reason.label("blocked"),
            blocked.c.refused_at,
        )
        .outerjoin(sent, sent.c.app_id == models.App.id)
        .outerjoin(blocked, blocked.c.app_id == models.App.id)
    )
    size = requests
    if (money := _money(view)) is not None:
        by_app = select(money.c.app_id, func.sum(money.c.amount).label("amount")).group_by(money.c.app_id).subquery()
        size = func.coalesce(by_app.c.amount, 0)
        apps = apps.outerjoin(by_app, by_app.c.app_id == models.App.id)
    # Every app with its place, which is worked out before any is left out.
    ranked = (
        apps.add_columns(
            size.label("size"), func.row_number().over(order_by=(size.desc(), func.lower(models.App.name))).label("place")
        )
        .where(~models.App.is_deleted)
        .cte("ranked")  # read twice, and worked out once
    )
    drawn = ranked.c.place <= BIGGEST
    if view.provider:  # a model is always picked with its provider
        drawn = and_(drawn, ranked.c.size > 0)
    if view.also is not None:
        drawn = or_(drawn, ranked.c.id == view.also)
    joining = (
        select(ranked.c.id)
        .where(ranked.c.blocked.is_not(None), ~drawn)
        .order_by(ranked.c.refused_at.desc(), ranked.c.place)
        .limit(MOST_JOINING)
    )
    return ranked, or_(drawn, ranked.c.id.in_(joining))


def is_other_app(view: MapView) -> ColumnElement[bool]:
    """An app that the map's line "other apps" stands for: it has some of what's measured, and the map doesn't draw it.
    The Apps page lists them by this too, so that the two can't disagree."""
    ranked, drawn = _ranked(view)
    return models.App.id.in_(select(ranked.c.id).where(~drawn, ranked.c.size > 0))


async def _apps(session: AsyncSession, view: MapView) -> dict:
    """"apps": the 20 biggest by what's measured, and then by name, before them the added one, whether or not it's
    one of the 20, and behind them the blocked ones that join. "blocked" is why, or None. "more_blocked": how many more
    are blocked than the map draws. "other_apps": every other one that has some of what's measured, biggest first,
    without its name. Deleted apps are in none of them. It's one query however many apps there are.

    On a map of money each has its "amount", and "other_apps_amount" is that of the others together."""
    ranked, drawn = _ranked(view)
    order = [ranked.c.place]
    if view.also is not None:
        # The added one comes first, so that it's seen beside the gateway without scrolling.
        order.insert(0, ranked.c.id != view.also)
    is_listed = or_(drawn, ranked.c.size > 0, ranked.c.blocked.is_not(None))
    listed = select(ranked, drawn.label("drawn")).where(is_listed).order_by(*order)
    rows = (await session.execute(listed)).mappings().all()
    is_money = view.measure != "requests"

    def described(row: Mapping) -> dict:
        numbers = {field: row[field] for field in ("id", "requests", "refused", "failed")}
        return numbers | ({"amount": money_text(row["size"])} if is_money else {})

    others = [row for row in rows if not row["drawn"] and row["size"]]
    found = {
        "apps": [
            described(row) | {"name": row["name"], "blocked": row["blocked"]} for row in rows if row["drawn"]
        ],
        "more_blocked": sum(1 for row in rows if row["blocked"] and not row["drawn"]),
        "other_apps": [described(row) for row in others],
    }
    if is_money:
        found["other_apps_amount"] = money_text(sum((row["size"] for row in others), Decimal(0)))
    return found


async def _amounts(session: AsyncSession, view: MapView) -> tuple[dict, dict[str, dict]]:
    """The "amount" of the gateway, which is all the money of this map, and of each provider that has a part of it.
    Empty for a map of requests."""
    money = _money(view)
    if money is None:
        return {}, {}
    by_provider = await read_dict(
        session,
        select(models.AiProvider.name, func.sum(money.c.amount))
        .join(money, money.c.ai_provider_id == models.AiProvider.id)
        .group_by(models.AiProvider.name),
    )
    total = sum(by_provider.values(), Decimal(0))
    return {"amount": money_text(total)}, {name: {"amount": money_text(part)} for name, part in by_provider.items()}


def _measured(view: MapView, group: ColumnElement, since: datetime) -> Select:
    """The map's requests that arrived from `since` to the view's end, measured for each value of `group`, as "part"."""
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
        .where(models.Request.created_at.between(since, view.end), *_went_there(view))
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


async def _traffic(session: AsyncSession, view: MapView) -> tuple[dict, dict]:
    """The gateway's card and the tiles that follow the timeframe. Both count everything that arrived, so also the
    requests of made-up keys and of deleted apps. With a provider, everything that went there."""
    start, end = view.start, view.end
    length = end - start
    # "The period before" is just as long and ends where this one starts, so both are read in one go: the rows
    # are the one from `start` on (True) and the one before it (False).
    periods = await session.execute(_measured(view, models.Request.created_at >= start, start - length))
    periods = {row.part: row for row in periods}
    # 1 to 12. The very last moment would make a 13th.
    part = func.least(
        func.width_bucket(func.extract("epoch", models.Request.created_at), start.timestamp(), end.timestamp(), PARTS),
        PARTS,
    )
    parts = {row.part: row for row in await session.execute(_measured(view, part, start))}
    now = periods.get(True)
    # How many wait for their answer now, whenever they arrived.
    waiting = select(func.count()).where(models.Request.status == "started", *_went_there(view))
    running = await session.scalar(waiting)
    counts = {name: getattr(now, name) if now else 0 for name in ("requests", "refused", "unknown_key")}
    gateway = {"running": running, **counts}
    return gateway, _traffic_tiles(now, periods.get(False), parts, length)


async def _spent(session: AsyncSession, provider: str | None) -> dict:
    """The Apps page's "Spent this month", added up over the apps that aren't deleted, and their monthly budgets: at
    this provider, or at all of them.
    A deleted app gets no top-up any more, so its last month would be counted for ever."""
    months = newest_months().join(models.App, models.App.id == models.Budget.app_id)
    months = months.where(~models.App.is_deleted)
    if provider:
        months = months.where(models.Budget.ai_provider_id == models.provider_id(provider))
    months = months.subquery()
    amount, budget = (
        await session.execute(
            select(
                func.coalesce(func.sum(months.c.spent_amount), 0), func.coalesce(func.sum(months.c.monthly_amount), 0)
            )
        )
    ).one()
    return {"amount": money_text(amount), "budget": money_text(budget)}


async def _tries(session: AsyncSession, view: MapView) -> dict[str, dict]:
    """How many tries of the timeframe's requests each provider answered, and how many failed there. A try that's
    still running or was cut off is in neither, and a provider that wasn't called isn't in it."""
    is_answered = and_(models.RequestAttempt.ended_at.is_not(None), ~models.RequestAttempt.is_failed)
    tries = await session.execute(
        select(
            models.AiProvider.name,
            func.count().filter(is_answered),
            func.count().filter(models.RequestAttempt.is_failed, ~WAS_CUT_OFF),
        )
        .join(models.RequestAttempt, models.RequestAttempt.ai_provider_id == models.AiProvider.id)
        .join(models.Request, models.Request.id == models.RequestAttempt.request_id)
        .where(models.Request.created_at.between(view.start, view.end), *tries_at(models.RequestAttempt, None, view.model))
        .group_by(models.AiProvider.name)
    )
    return {provider: {"answered": answered, "failed": failed} for provider, answered, failed in tries}


async def describe_live_map(
    session: AsyncSession, settings: Settings, providers: dict[str, Provider], view: MapView
) -> dict:
    """Counts what happened from the view's start to its end, both moments included. "Spent this month" and the
    monthly budgets don't follow them, and neither do blocked apps and the providers' states: those are of now."""
    tries = await _tries(session, view)
    gateway, tiles = await _traffic(session, view)
    all_money, by_provider = await _amounts(session, view)
    states = await provider_states(session, view.now)
    since = await states_since(session, states, view.now)
    nothing = {"answered": 0, "failed": 0} | ({"amount": "0.00"} if all_money else {})
    return {
        "price_list": settings.price_list,
        "tiles": tiles | {"spent": await _spent(session, view.provider)},
        **await _apps(session, view),
        "gateway": gateway | all_money,
        "providers": [
            provider
            | {"state": states[provider["name"]], "since": since.get(provider["name"])}
            | nothing
            | tries.get(provider["name"], {})
            | by_provider.get(provider["name"], {})
            # A budget is the provider's, so on its map the models under it stay all of them.
            | ({"models": [view.model]} if view.model and view.measure != "budget" else {})
            for provider in await describe_providers(session, settings, providers)
            if view.provider in (None, provider["name"])
        ],
    }
