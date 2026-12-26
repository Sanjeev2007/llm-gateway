"""The usage numbers: the request log of a timeframe added up, for all apps or for one."""
from collections.abc import Mapping, Sequence
import csv
from datetime import date, datetime, timedelta
from decimal import Decimal
import io
from itertools import groupby

from sqlalchemy import (
    ARRAY,
    ColumnElement,
    DateTime,
    Row,
    Select,
    and_,
    cast,
    desc,
    func,
    literal_column,
    select,
    true,
    tuple_,
)
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.clock import day_start
from app.core.errors import PROVIDER_LABELS
from app.core.settings import DEMO_PRICE_LIST
from app.core.text import money_text
from app.models import AiProvider, App, Budget, BudgetMonth, GatewayKey, Request, RequestAttempt
from app.services.app_budgets import money_now
from app.services.app_lookup import find_app
from app.services.request_queries import ATTEMPT_SUMS, TOOK, counted, took_ms, tried_at, tries_at
from app.services.top_ups import bring_due_budgets_up_to_date, next_top_up_date

TOP_REASONS = 10

COUNTS = ("requests", "done", "refused", "failed", "tokens_in", "tokens_out")
COSTS = ("real_cost", "demo_cost")
TIMES = ("median_ms", "p95_ms")
# int: PostgreSQL adds up whole numbers to a Decimal, which would be sent as text.
SENT_AS = dict.fromkeys(COUNTS, int) | dict.fromkeys(COSTS, money_text) | dict.fromkeys(TIMES, took_ms)
NOTHING = dict.fromkeys(COUNTS + COSTS, 0) | dict.fromkeys(TIMES)


def _as_sent(row: Mapping) -> dict:
    """Those of the numbers that this row has, as the dashboard gets them."""
    return {name: send(row[name]) for name, send in SENT_AS.items() if name in row}


def _step_for(length: timedelta) -> str:
    """How long a step of the graph is, so that a timeframe has neither one or two of them nor hundreds."""
    an_hour_more = timedelta(hours=1)  # as much longer as some days are when the clocks go back
    if length <= timedelta(hours=1):
        return "5-minutes"
    if length <= timedelta(days=3) + an_hour_more:
        return "hour"
    if length <= timedelta(days=120) + an_hour_more:
        return "day"
    return "month"


def _step_start(step: str, moment: datetime) -> datetime:
    """When the step with this moment in it began, on the gateway's clock."""
    local = moment.astimezone()
    if step == "5-minutes":
        return local.replace(minute=local.minute // 5 * 5, second=0, microsecond=0)
    if step == "hour":
        return local.replace(minute=0, second=0, microsecond=0)
    return day_start(local.date() if step == "day" else local.date().replace(day=1))


# This much after a step's start is the next one, however long that day or month is.
INTO_THE_NEXT = {
    "5-minutes": timedelta(minutes=5),
    "hour": timedelta(hours=1),
    "day": timedelta(hours=36),
    "month": timedelta(days=40),
}


def _step_starts(step: str, start: datetime, end: datetime) -> list[datetime]:
    """When each step begins. The first may begin before `start`. None begins at `end`, which is the last one's."""
    starts = [_step_start(step, start)]
    while (following := _step_start(step, starts[-1] + INTO_THE_NEXT[step])) < end:
        starts.append(following)
    return starts


def _added_up(counted_tries: list[ColumnElement[bool]], *columns: ColumnElement) -> Select:
    """`columns`, and the numbers of requests added up. The caller says which requests, and how they're grouped."""
    # Each request's attempts are added up first: joined as they are, a request with two attempts would count twice.
    attempts = select(*ATTEMPT_SUMS).where(RequestAttempt.request_id == Request.id, *counted_tries).lateral()
    answered = Request.status == "done"
    return (
        select(
            *columns,
            func.count().label("requests"),
            counted("done"),
            counted("refused"),
            counted("failed"),
            *(func.coalesce(func.sum(column), 0).label(column.name) for column in attempts.c),
            func.percentile_cont(0.5).within_group(TOOK).filter(answered).label("median_ms"),
            func.percentile_cont(0.95).within_group(TOOK).filter(answered).label("p95_ms"),
        )
        .select_from(Request)
        .join(attempts, true())  # always one row, of empty values when there's no attempt
    )


async def _total_steps_and_apps(
    session: AsyncSession,
    sent: list[ColumnElement[bool]],
    counted_tries: list[ColumnElement[bool]],
    starts: list[datetime],
    cost: str,
) -> tuple[dict, list[dict], list[dict]]:
    """All the numbers of these requests: together, for every step (also one without a request), and for every app
    that sent any, also a deleted one. Highest cost first, and made-up keys as one row, the last."""
    found = await session.execute(
        _added_up(
            counted_tries,
            func.width_bucket(Request.created_at, cast(starts, ARRAY(DateTime(timezone=True)))).label("step"),
            (func.grouping(App.id) == 0).label("is_app"),
            App.id,
            App.name,
            App.is_deleted,
            func.max(Request.created_at).label("last_request"),
        )
        .outerjoin(GatewayKey, GatewayKey.id == Request.gateway_key_id)
        .outerjoin(App, App.id == GatewayKey.app_id)
        .where(*sent)
        # The three in one go: reading the requests is what takes long. () is all of them together, and that row
        # is there even without a request.
        .group_by(func.grouping_sets(tuple_(), literal_column("step"), tuple_(App.id, App.name, App.is_deleted)))
        .order_by(App.id.is_(None), desc(cost), func.lower(App.name))
    )
    rows = found.mappings().all()
    [total] = [_as_sent(row) for row in rows if row["step"] is None and not row["is_app"]]
    by_step = {row["step"]: row for row in rows if row["step"] is not None}
    series = [
        {"starts_at": starts_at, **_as_sent(by_step.get(step, NOTHING))} for step, starts_at in enumerate(starts, 1)
    ]
    apps = [
        {
            "app": None if row["id"] is None else {"id": row["id"], "name": row["name"], "deleted": row["is_deleted"]},
            **_as_sent(row),
            "last_request": row["last_request"],
        }
        for row in rows
        if row["is_app"]
    ]
    return total, series, apps


async def _before(
    session: AsyncSession,
    sent: list[ColumnElement[bool]],
    counted_tries: list[ColumnElement[bool]],
    start: datetime,
    end: datetime,
) -> dict | None:
    """The numbers of the period just as long that ends where this one starts. None without a request in it."""
    earlier = and_(Request.created_at >= start - (end - start), Request.created_at < start)
    found = await session.execute(_added_up(counted_tries).where(*sent, earlier))
    row = found.mappings().one()
    return _as_sent(row) if row["requests"] else None


async def _models(
    session: AsyncSession, sent: list[ColumnElement[bool]], counted_tries: list[ColumnElement[bool]], cost: str
) -> list[dict]:
    """The models that were tried, highest cost first. A try that failed before any model answered has none."""
    # Per request first, so that a request with two tries at one model counts there once.
    tried = (
        select(
            AiProvider.name.label("provider"),
            RequestAttempt.model_name.label("model"),
            Request.status,
            TOOK.label("took"),
            func.bool_or(~RequestAttempt.is_failed).label("model_answered"),
            *ATTEMPT_SUMS,
        )
        .join(RequestAttempt, RequestAttempt.request_id == Request.id)
        .join(AiProvider, AiProvider.id == RequestAttempt.ai_provider_id)
        .where(*sent, RequestAttempt.model_name.is_not(None), *counted_tries)
        .group_by(Request.id, AiProvider.name, RequestAttempt.model_name)
        .subquery()
    )
    # A request that another model answered after this one failed says nothing about how fast this one is.
    answered = and_(tried.c.status == "done", tried.c.model_answered)
    found = await session.execute(
        select(
            tried.c.provider,
            tried.c.model,
            func.count().label("requests"),
            *(func.coalesce(func.sum(tried.c[each.name]), 0).label(each.name) for each in ATTEMPT_SUMS),
            func.percentile_cont(0.5).within_group(tried.c.took).filter(answered).label("median_ms"),
        )
        .group_by(tried.c.provider, tried.c.model)
        .order_by(desc(cost), tried.c.provider, tried.c.model)
    )
    return [{"provider": row["provider"], "model": row["model"], **_as_sent(row)} for row in found.mappings()]


async def _reasons(session: AsyncSession, sent: list[ColumnElement[bool]], unanswered: int) -> list[dict]:
    """Why requests were refused or failed, most frequent first: ten reasons, then the rest of the `unanswered`."""
    count = func.count()
    found = await session.execute(
        select(Request.status, Request.status_reason.label("reason"), count.label("requests"))
        .where(*sent, Request.status.in_(("refused", "failed")))
        .group_by(Request.status, Request.status_reason)
        .order_by(count.desc(), Request.status_reason, Request.status)
        .limit(TOP_REASONS)
    )
    reasons = [dict(row) for row in found.mappings()]
    rest = unanswered - sum(row["requests"] for row in reasons)
    return reasons + ([{"status": None, "reason": None, "requests": rest}] if rest else [])


def _kept_to(
    provider: str | None, model: str | None
) -> tuple[list[ColumnElement[bool]], list[ColumnElement[bool]]]:
    """Which requests, and which of their tries, count with this provider or model picked (neither: all of them)."""
    if not (provider or model):
        return [], []
    # A request can have tries at two providers, and the other one's tokens and cost mustn't come along.
    return [tried_at(provider, model)], tries_at(RequestAttempt, provider, model)


def _cost_name(price_list: str) -> str:
    """The cost that counts with the price list in use."""
    return "demo_cost" if price_list == DEMO_PRICE_LIST else "real_cost"


async def describe_usage_csv(
    session_factory: async_sessionmaker[AsyncSession],
    price_list: str,
    start: datetime,
    end: datetime,
    provider: str | None = None,
    model: str | None = None,
) -> str:
    """The Usage page's "By app" as a CSV file: the same rows in the same order, all of them."""
    sent, counted_tries = _kept_to(provider, model)
    sent.append(Request.created_at.between(start, end))
    cost = _cost_name(price_list)
    async with session_factory() as session:
        # One step over the whole timeframe: only the apps are wanted.
        _, _, apps = await _total_steps_and_apps(session, sent, counted_tries, [start], cost)
    file = io.StringIO()
    rows = csv.writer(file)
    cost_head = "Cost (demo)" if price_list == DEMO_PRICE_LIST else "Cost"
    rows.writerow(["App", "Requests", "Tokens in", "Tokens out", cost_head, "Median reply (ms)", "Last request"])
    for row in apps:
        rows.writerow(
            [
                _cell_name(row["app"]),
                row["requests"],
                row["tokens_in"],
                row["tokens_out"],
                row[cost],
                row["median_ms"],
                row["last_request"].astimezone().strftime("%Y-%m-%d %H:%M:%S"),
            ]
        )
    return file.getvalue()


def _cell_name(app: dict | None) -> str:
    """An app's name as the table says it, safe to open in a spreadsheet, which would run it as a formula."""
    if app is None:
        return "No app"
    name = app["name"]
    if name.startswith(("=", "+", "-", "@")):
        name = "'" + name
    return f"{name} (deleted)" if app["deleted"] else name


async def describe_usage(
    session_factory: async_sessionmaker[AsyncSession],
    price_list: str,
    start: datetime,
    end: datetime,
    app_id: int | None = None,
    provider: str | None = None,
    model: str | None = None,
) -> dict:
    """What arrived from `start` to `end`, both moments included, added up. With an app: only what that app sent,
    and without "apps". With a provider or a model: only the requests tried there, and of their tries only those.
    "before" is the same for the period right before, as long as this one."""
    async with session_factory() as session:
        # All queries see the database as it is at the first one. Otherwise a request that ends in between would be
        # in one part of the answer and not in another.
        await session.connection(execution_options={"isolation_level": "REPEATABLE READ"})
        sent, counted_tries = _kept_to(provider, model)  # which requests, whenever they arrived
        if app_id is not None:
            await find_app(session, app_id)
            sent.append(Request.gateway_key_id.in_(select(GatewayKey.id).where(GatewayKey.app_id == app_id)))
        before = await _before(session, sent, counted_tries, start, end)
        sent.append(Request.created_at.between(start, end))
        step = _step_for(end - start)
        cost = _cost_name(price_list)
        starts = _step_starts(step, start, end)
        total, series, apps = await _total_steps_and_apps(session, sent, counted_tries, starts, cost)
        usage = {
            "price_list": price_list,
            "step": step,
            "total": total,
            "before": before,
            "series": series,
            "models": await _models(session, sent, counted_tries, cost),
            "reasons": await _reasons(session, sent, total["refused"] + total["failed"]),
        }
        if app_id is None:
            usage["apps"] = apps
    return usage


def _budget_bar(months: Sequence[Row], today: date) -> tuple[tuple, dict] | None:
    """One budget's bar, with the numbers of the app's Budgets section, and what gives it its place in the list.
    None if it counts as no budget. `months` is all of them, oldest first.
    """
    current = months[-1]
    left, reserved, month_is_over = money_now(months, today)
    if current.monthly_amount <= 0 and left <= 0:
        return None

    spent = Decimal(0) if month_is_over else current.spent_amount
    # A $0 budget gets no new month, so what's left goes on being spent from its last one.
    spent_at_this_rate = current.spent_amount if current.monthly_amount <= 0 else spent
    # Spent per day since this month began, both ends counted. The day it began says too little to go by.
    days = (today - current.month_starts_on).days + 1
    days_left = None
    if left <= 0:
        days_left = Decimal(0)
    elif spent_at_this_rate > 0 and days > 1:
        days_left = left * days / spent_at_this_rate
    # The cap keeps a tiny spend from giving a date past the last one there is.
    runs_out_on = None if days_left is None else today + timedelta(days=min(int(days_left), 36500))
    next_top_up_on = None if month_is_over or current.monthly_amount <= 0 else next_top_up_date(months)

    # First those with nothing left, then those that run out, soonest first. Behind them those that don't (nothing
    # to go by, or the top-up comes sooner), with the smallest share of their money left first.
    if left <= 0:
        place = (0, 0)
    elif runs_out_on is not None and (next_top_up_on is None or runs_out_on < next_top_up_on):
        place = (1, days_left)
    else:
        place = (2, left / max(current.monthly_amount, left + spent))  # the share of the bar's full length
    return (*place, current.name.lower(), list(PROVIDER_LABELS).index(current.provider)), {
        "app": {"id": current.app_id, "name": current.name},
        "provider": current.provider,
        "monthly_amount": money_text(current.monthly_amount),
        "spent": money_text(spent),
        "reserved": money_text(reserved),
        "left": money_text(left),
        "alert_amount": money_text(current.alert_below_amount),
        "runs_out_on": runs_out_on,
        "next_top_up_on": next_top_up_on,
    }


async def describe_budget_bars(session_factory: async_sessionmaker[AsyncSession], today: date, show: int) -> dict:
    """The first `show` budgets of the apps that aren't deleted, and whether there are more."""
    await bring_due_budgets_up_to_date(session_factory, today)
    # Every budget in one go: which run out first is only known once all are worked out.
    query = (
        select(
            Budget.id.label("budget_id"),
            App.id.label("app_id"),
            App.name,
            AiProvider.name.label("provider"),
            Budget.monthly_amount,
            Budget.alert_below_amount,
            BudgetMonth.month_starts_on,
            BudgetMonth.carried_over_amount,
            BudgetMonth.added_amount,
            BudgetMonth.spent_amount,
            BudgetMonth.reserved_amount,
        )
        .join(App, App.id == Budget.app_id)
        .join(AiProvider, AiProvider.id == Budget.ai_provider_id)
        .join(BudgetMonth, BudgetMonth.budget_id == Budget.id)
        .where(~App.is_deleted)
        .order_by(Budget.id, BudgetMonth.month_starts_on, BudgetMonth.id)
    )
    async with session_factory() as session:
        rows = (await session.execute(query)).all()
    bars = [_budget_bar(list(months), today) for _, months in groupby(rows, key=lambda row: row.budget_id)]
    in_order = sorted((bar for bar in bars if bar), key=lambda bar: bar[0])
    return {"budgets": [bar for _, bar in in_order[:show]], "more": len(in_order) > show}
