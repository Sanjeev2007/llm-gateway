"""What the Apps page lists: 50 apps at a time, in the same few queries however many apps there are."""
from collections.abc import Sequence
from datetime import date, datetime, timedelta
from decimal import Decimal

from sqlalchemy import ColumnElement, func, or_, select, tuple_
from sqlalchemy.dialects.postgresql import distinct_on
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from sqlalchemy.orm import aliased

from app.core.search import contains
from app.core.text import money_text
from app.models import App, AppDeveloper, Budget, BudgetMonth, Developer, GatewayKey, Request
from app.services.keys import key_start
from app.services.top_ups import UNUSED_MONTHS_BEFORE_STOP, add_months, bring_due_budgets_up_to_date

PAGE_SIZE = 50
# By name, deleted ones last. No two apps have the same name in small letters.
ORDER = (App.is_deleted, func.lower(App.name))

# "Used" means a request passed the budget check: a refused one doesn't count. An app's page goes by this too.
PASSED_THE_BUDGET = Request.budget_month_id.is_not(None)
LAST_USED = func.max(Request.created_at).filter(PASSED_THE_BUDGET)


def _status(app: App, used_or_added_at: datetime, today: date) -> str:
    if app.is_deleted:
        return "deleted"
    stops_on = add_months(used_or_added_at.astimezone().date(), UNUSED_MONTHS_BEFORE_STOP)
    return "unused" if stops_on <= today else "active"


def _describe_key(key: GatewayKey | None) -> dict:
    if key is None:
        return {"key_state": "none", "key_start": None}
    if key.is_cancelled:
        return {"key_state": "cancelled", "key_start": None}
    return {"key_state": "working", "key_start": key_start(key)}


def _found_by(words: str) -> ColumnElement[bool]:
    """Any part of the app's name, or of the name or email of a developer who is on it now."""
    by_developer = (
        select(AppDeveloper.app_id)
        .join(Developer, Developer.id == AppDeveloper.developer_id)
        .where(or_(contains(Developer.name, words), contains(Developer.email, words)))
    )
    return or_(contains(App.name, words), App.id.in_(by_developer))


async def list_apps(
    session_factory: async_sessionmaker[AsyncSession], now: datetime, today: date, search: str, after: int | None
) -> dict:
    """50 apps, how many there are in all for this search, and whether there are more behind these.

    `after` is the id of the last app shown.
    """
    matching = [_found_by(search)] if search else []
    query = select(App).where(*matching).order_by(*ORDER).limit(PAGE_SIZE + 1)  # one more, to tell if there's more
    if after is not None:
        # Behind where that app is now, also if it was renamed or deleted and no longer matches.
        last = aliased(App)
        query = query.where(last.id == after, tuple_(*ORDER) > tuple_(last.is_deleted, func.lower(last.name)))
    async with session_factory() as session:
        total = await session.scalar(select(func.count()).select_from(App).where(*matching))
        apps = (await session.scalars(query)).all()
    rows = await _rows(session_factory, apps[:PAGE_SIZE], now, today)
    return {"apps": rows, "total": total, "more": len(apps) > PAGE_SIZE}


async def list_apps_by_id(
    session_factory: async_sessionmaker[AsyncSession], app_ids: list[int], now: datetime, today: date
) -> list[dict]:
    """The rows of these apps, in the list's order."""
    async with session_factory() as session:
        apps = (await session.scalars(select(App).where(App.id.in_(app_ids)).order_by(*ORDER))).all()
    return await _rows(session_factory, apps, now, today)


async def _rows(
    session_factory: async_sessionmaker[AsyncSession], apps: Sequence[App], now: datetime, today: date
) -> list[dict]:
    """What the page shows of these apps, in the same few queries however many there are."""
    app_ids = [app.id for app in apps]
    # An app that wasn't used since its top-up day still has last month as its newest.
    await bring_due_budgets_up_to_date(session_factory, today, app_ids)
    async with session_factory() as session:
        return await _read_rows(session, apps, app_ids, now, today)


async def _read_rows(
    session: AsyncSession, apps: Sequence[App], app_ids: list[int], now: datetime, today: date
) -> list[dict]:
    developers = dict(
        (
            await session.execute(
                select(AppDeveloper.app_id, func.count())
                .where(AppDeveloper.app_id.in_(app_ids))
                .group_by(AppDeveloper.app_id)
            )
        ).all()
    )
    # One key per app: the working one if there is one, because false sorts before true.
    one_per_app = (
        select(GatewayKey)
        .ext(distinct_on(GatewayKey.app_id))
        .where(GatewayKey.app_id.in_(app_ids))
        .order_by(GatewayKey.app_id, GatewayKey.is_cancelled)
    )
    keys = {key.app_id: key for key in await session.scalars(one_per_app)}
    # Both through all of an app's keys, cancelled ones too, and both through the index on a key's requests
    # by time, so that a page doesn't read the whole request log.
    in_last_week = dict(
        (
            await session.execute(
                select(GatewayKey.app_id, func.count())
                .join(Request, Request.gateway_key_id == GatewayKey.id)
                .where(GatewayKey.app_id.in_(app_ids), Request.created_at >= now - timedelta(days=7))
                .group_by(GatewayKey.app_id)
            )
        ).all()
    )
    # Each key's newest use: only as far back as that one is read, not all it ever sent.
    newest_use = (
        select(Request.created_at)
        .where(Request.gateway_key_id == GatewayKey.id, PASSED_THE_BUDGET)
        .order_by(Request.created_at.desc())
        .limit(1)
        .scalar_subquery()
    )
    last_use = dict(
        (
            await session.execute(
                select(GatewayKey.app_id, func.max(newest_use))
                .where(GatewayKey.app_id.in_(app_ids))
                .group_by(GatewayKey.app_id)
            )
        ).all()
    )
    newest_months = (
        select(Budget.app_id, BudgetMonth.spent_amount)
        .join(Budget, Budget.id == BudgetMonth.budget_id)
        .where(Budget.app_id.in_(app_ids))
        .ext(distinct_on(BudgetMonth.budget_id))
        .order_by(BudgetMonth.budget_id, BudgetMonth.month_starts_on.desc())
        .subquery()
    )
    spent = dict(
        (
            await session.execute(
                select(newest_months.c.app_id, func.sum(newest_months.c.spent_amount))
                .group_by(newest_months.c.app_id)
            )
        ).all()
    )

    rows = []
    for app in apps:
        last_used = last_use.get(app.id)
        rows.append(
            {
                "id": app.id,
                "name": app.name,
                "status": _status(app, last_used or app.created_at, today),
                **_describe_key(keys.get(app.id)),
                "developers": developers.get(app.id, 0),
                "requests_7d": in_last_week.get(app.id, 0),
                "spent": money_text(spent.get(app.id, Decimal(0))),
                "last_used": last_used,
            }
        )
    return rows
