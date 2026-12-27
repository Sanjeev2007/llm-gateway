"""What the Apps page lists: 50 apps at a time, in the same few queries however many apps there are."""
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import Decimal
from functools import partial
from typing import Literal

from sqlalchemy import CTE, ColumnElement, Select, and_, false, func, literal_column, or_, select
from sqlalchemy.dialects.postgresql import distinct_on
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.clock import day_start
from app.core.db import read_dict
from app.core.paging import ROWS_TO_READ, first_page
from app.core.search import contains, field_conditions
from app.core.text import money_text
from app.models import App, AppDeveloper, Budget, BudgetMonth, Developer, GatewayKey, Request
from app.services.keys import key_start
from app.services.top_ups import UNUSED_MONTHS_BEFORE_STOP, add_months, bring_due_budgets_up_to_date

# By name, deleted ones last. No two apps have the same name in small letters.
ORDER = (App.is_deleted, func.lower(App.name))


@dataclass(frozen=True)
class SortedBy:
    """The column that the list is sorted by, and which way."""

    sort: Literal["name", "developers", "requests", "spent", "last_used"] = "name"
    order: Literal["asc", "desc"] = "asc"


def _in_use_since(today: date) -> datetime:
    """An app last used, or added, before this moment is unused: 3 months have gone since that day."""
    day = add_months(today, -UNUSED_MONTHS_BEFORE_STOP)
    # On from there while the day's 3 months are over too. At a month's end several days end on the same one:
    # 3 months after 28, 29 and 30 November is 28 February.
    while add_months(day, UNUSED_MONTHS_BEFORE_STOP) <= today:
        day += timedelta(days=1)
    return day_start(day)


def _status(app: App, used_or_added_at: datetime, today: date) -> str:
    if app.is_deleted:
        return "deleted"
    return "unused" if used_or_added_at < _in_use_since(today) else "active"


def _describe_key(key: GatewayKey | None) -> dict:
    if key is None:
        return {"key_state": "none", "key_start": None}
    if key.is_cancelled:
        return {"key_state": "cancelled", "key_start": None}
    return {"key_state": "working", "key_start": key_start(key)}


# How many developers each app has.
DEVELOPER_COUNTS = select(AppDeveloper.app_id, func.count().label("count")).group_by(AppDeveloper.app_id)
# How many requests each app sent, through all of its keys, cancelled ones too.
REQUEST_COUNTS = (
    select(GatewayKey.app_id, func.count().label("requests"))
    .join(Request, Request.gateway_key_id == GatewayKey.id)
    .group_by(GatewayKey.app_id)
)


# Each key's newest use, by a request that wasn't refused: only as far back as that one is read, not all it ever sent.
NEWEST_USE = (
    select(Request.created_at)
    .where(Request.gateway_key_id == GatewayKey.id, Request.status != "refused")
    .order_by(Request.created_at.desc())
    .limit(1)
    .scalar_subquery()
)


def _holds(words: str, columns: tuple = (Developer.name, Developer.email)) -> ColumnElement[bool]:
    """A developer has these words in one of these columns: by default name or email."""
    return or_(*(contains(column, words) for column in columns))


def has_developer(words: str, columns: tuple = (Developer.name, Developer.email)) -> ColumnElement[bool]:
    """A developer who is on the app now holds these words."""
    by_developer = (
        select(AppDeveloper.app_id)
        .join(Developer, Developer.id == AppDeveloper.developer_id)
        .where(_holds(words, columns))
    )
    return App.id.in_(by_developer)


def _has_status(word: str, today: date) -> ColumnElement[bool]:
    """The app's status starts with this word: active, unused or deleted. By the rule of _status, over all apps."""
    last_use = select(func.max(NEWEST_USE)).where(GatewayKey.app_id == App.id).scalar_subquery()
    unused = func.coalesce(last_use, App.created_at) < _in_use_since(today)
    statuses = {
        "active": and_(~App.is_deleted, ~unused),
        "unused": and_(~App.is_deleted, unused),
        "deleted": App.is_deleted,
    }
    return or_(false(), *(fits for status, fits in statuses.items() if status.startswith(word.lower())))


def _named(words: str) -> ColumnElement[bool]:
    """Any part of the app's name, or of the name of a developer who is on it now."""
    return or_(contains(App.name, words), has_developer(words, (Developer.name,)))


def _found_by(words: str) -> ColumnElement[bool]:
    """Any part of the app's name, or of the name or email of a developer who is on it now."""
    return or_(contains(App.name, words), has_developer(words))


def _matches(search: str, today: date) -> list[ColumnElement[bool]]:
    """What the search box takes: these fields, and words for an app's name or a developer."""
    fields = {
        "name": _named,
        "email": partial(has_developer, columns=(Developer.email,)),
        "developer": has_developer,
        "people": has_developer,
        "status": partial(_has_status, today=today),
        # Keys are only looked through on Enter, by the address for admins, which saves the look (keys.py).
        "key": lambda _: false(),
    }
    return field_conditions(search, fields, _found_by)


def _why_found(search: str) -> list[ColumnElement[bool]]:
    """What makes a developer of a found app the reason it was found: any one of these. For name: and plain words
    only if the app's own name doesn't hold them, or a search like "a" would name a developer on every row."""

    def beside_the_apps_name(words, columns=(Developer.name, Developer.email)):
        return and_(~contains(App.name, words), _holds(words, columns))

    fields = {
        "name": partial(beside_the_apps_name, columns=(Developer.name,)),
        "email": partial(_holds, columns=(Developer.email,)),
        "developer": _holds,
        "people": _holds,
        "status": lambda _: false(),
        "key": lambda _: false(),
    }
    return field_conditions(search, fields, beside_the_apps_name)


# When each app was last used, through all of its keys, cancelled ones too.
LAST_USES = select(GatewayKey.app_id, func.max(NEWEST_USE).label("last_use")).group_by(GatewayKey.app_id)


async def last_uses(session: AsyncSession, app_ids: list[int]) -> dict[int, datetime | None]:
    """When each of these apps was last used: a request passed the budget check, so a refused one doesn't count.

    An app that never had a key isn't in it.
    """
    return await read_dict(session, LAST_USES.where(GatewayKey.app_id.in_(app_ids)))


def newest_months() -> Select:
    """Each budget's newest month, whose spending is "Spent this month" on the Apps page and on the Live map, and
    whose alert is the one that counts."""
    return (
        select(Budget.app_id, Budget.monthly_amount, BudgetMonth.spent_amount)
        .join(Budget, Budget.id == BudgetMonth.budget_id)
        .ext(distinct_on(BudgetMonth.budget_id))
        .order_by(BudgetMonth.budget_id, BudgetMonth.month_starts_on.desc())
    )


def _in_last_week(now: datetime) -> Select:
    """"Requests (7 d)" of each app that sent any."""
    return REQUEST_COUNTS.where(Request.created_at >= now - timedelta(days=7))


def _spent(*only: ColumnElement[bool]) -> Select:
    """"Spent this month" of each app that has a budget, at all providers together."""
    months = newest_months().where(*only).subquery()
    return select(months.c.app_id, func.sum(months.c.spent_amount).label("spent")).group_by(months.c.app_id)


def _places(by: SortedBy, now: datetime) -> CTE:
    """Each app's place in the list, of all apps there are: deleted ones last, and equal ones by name."""
    places = select(App.id)
    if by.sort == "name":
        value = func.lower(App.name)
    else:
        values = {
            "developers": DEVELOPER_COUNTS,
            "requests": _in_last_week(now),
            "spent": _spent(),
            "last_used": LAST_USES,
        }[by.sort].subquery()
        app_id, value = values.c
        places = places.outerjoin(values, app_id == App.id)
        # An app that isn't in there has none of it. Never used counts as the oldest.
        value = func.coalesce(value, literal_column("'-infinity'::timestamptz") if by.sort == "last_used" else 0)
    order = (App.is_deleted, value.desc() if by.order == "desc" else value, func.lower(App.name))
    return places.add_columns(func.row_number().over(order_by=order).label("place")).cte("places")


async def list_apps(
    session_factory: async_sessionmaker[AsyncSession],
    now: datetime,
    today: date,
    search: str,
    after: int | None,
    only: ColumnElement[bool] | None = None,
    by: SortedBy = SortedBy(),
) -> dict:
    """50 apps, and whether there are more behind these. `after` is the id of the last app shown.

    `only` keeps the list to some of the apps, and then "of" says how many those are, whatever is searched.
    """
    kept_to = [] if only is None else [only]
    places = _places(by, now)
    query = select(App).join(places, places.c.id == App.id).where(*kept_to, *_matches(search, today))
    if after is not None:
        # Behind where that app is now, also if it was renamed or deleted and no longer matches.
        query = query.where(places.c.place > select(places.c.place).where(places.c.id == after).scalar_subquery())
    if by.sort == "spent":
        # Before the sort, or an app whose month is over would have the place of what it spent in that one.
        await bring_due_budgets_up_to_date(session_factory, today)
    async with session_factory() as session:
        apps, more = first_page((await session.scalars(query.order_by(places.c.place).limit(ROWS_TO_READ))).all())
        total = {}
        if only is not None:
            total = {"of": await session.scalar(select(func.count()).select_from(App).where(only))}
    return {"apps": await _rows(session_factory, apps, now, today, search), "more": more, **total}


async def list_apps_by_id(
    session_factory: async_sessionmaker[AsyncSession], app_ids: list[int], now: datetime, today: date
) -> list[dict]:
    """The rows of these apps, in the list's order."""
    async with session_factory() as session:
        apps = (await session.scalars(select(App).where(App.id.in_(app_ids)).order_by(*ORDER))).all()
    return await _rows(session_factory, apps, now, today)


async def _rows(
    session_factory: async_sessionmaker[AsyncSession], apps: Sequence[App], now: datetime, today: date, search: str = ""
) -> list[dict]:
    """What the page shows of these apps, in the same few queries however many there are. `search` is what found
    them: each row then names the developers it was found by."""
    if not apps:
        return []
    app_ids = [app.id for app in apps]
    # An app that wasn't used since its top-up day still has last month as its newest.
    await bring_due_budgets_up_to_date(session_factory, today, app_ids)
    async with session_factory() as session:
        developers = await read_dict(session, DEVELOPER_COUNTS.where(AppDeveloper.app_id.in_(app_ids)))
        # One key per app: the working one if there is one, because false sorts before true.
        one_per_app = (
            select(GatewayKey)
            .ext(distinct_on(GatewayKey.app_id))
            .where(GatewayKey.app_id.in_(app_ids))
            .order_by(GatewayKey.app_id, GatewayKey.is_cancelled)
        )
        keys = {key.app_id: key for key in await session.scalars(one_per_app)}
        # This and the last use both go through all of an app's keys, cancelled ones too, and both through the
        # index on a key's requests by time, so that a page doesn't read the whole request log.
        in_last_week = await read_dict(session, _in_last_week(now).where(GatewayKey.app_id.in_(app_ids)))
        last_use = await last_uses(session, app_ids)
        spent = await read_dict(session, _spent(Budget.app_id.in_(app_ids)))
        found_by = {}
        if search:
            matched = (
                select(AppDeveloper.app_id, Developer.name)
                .join(Developer, Developer.id == AppDeveloper.developer_id)
                .join(App, App.id == AppDeveloper.app_id)
                .where(AppDeveloper.app_id.in_(app_ids), or_(false(), *_why_found(search)))
                .order_by(func.lower(Developer.name), Developer.id)
            )
            for app_id, name in await session.execute(matched):
                found_by.setdefault(app_id, []).append(name)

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
                "found_by_developers": found_by.get(app.id, []),
                "requests_7d": in_last_week.get(app.id, 0),
                "spent": money_text(spent.get(app.id, Decimal(0))),
                "last_used": last_used,
            }
        )
    return rows
