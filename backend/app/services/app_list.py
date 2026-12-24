"""What the Apps page lists, in the same few queries however many apps there are."""
from datetime import date, datetime, timedelta
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import distinct_on
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.text import money_text
from app.models import App, AppDeveloper, AuditRecord, Budget, BudgetMonth, GatewayKey, Request
from app.services.keys import key_start
from app.services.top_ups import UNUSED_MONTHS_BEFORE_STOP, add_months

# "Used" means a request passed the budget check: a refused one doesn't count. An app's page goes by this too.
LAST_USED = func.max(Request.created_at).filter(Request.budget_month_id.is_not(None))


def _status(app: App, used_or_added_at: datetime | None, today: date) -> str:
    if app.is_deleted:
        return "deleted"
    # None: never used, and added before the audit recorded it, so there is no day to count from.
    if used_or_added_at is None:
        return "active"
    stops_on = add_months(used_or_added_at.astimezone().date(), UNUSED_MONTHS_BEFORE_STOP)
    return "unused" if stops_on <= today else "active"


def _describe_key(key: GatewayKey | None) -> dict:
    if key is None:
        return {"key_state": "none", "key_start": None}
    if key.is_cancelled:
        return {"key_state": "cancelled", "key_start": None}
    return {"key_state": "working", "key_start": key_start(key)}


async def list_apps(session: AsyncSession, now: datetime, today: date) -> list[dict]:
    """Every app by name, deleted ones last. The budgets must already be up to date."""
    apps = await session.scalars(select(App).order_by(App.is_deleted, func.lower(App.name)))

    developers = dict(
        (await session.execute(select(AppDeveloper.app_id, func.count()).group_by(AppDeveloper.app_id))).all()
    )
    # One key per app: the working one if there is one, because false sorts before true.
    one_per_app = (
        select(GatewayKey)
        .ext(distinct_on(GatewayKey.app_id))
        .order_by(GatewayKey.app_id, GatewayKey.is_cancelled)
    )
    keys = {key.app_id: key for key in await session.scalars(one_per_app)}
    # Through all of an app's keys, cancelled ones too.
    requests = {
        app_id: (in_last_week, last_used)
        for app_id, in_last_week, last_used in await session.execute(
            select(
                GatewayKey.app_id,
                func.count().filter(Request.created_at >= now - timedelta(days=7)),
                LAST_USED,
            )
            .join(Request, Request.gateway_key_id == GatewayKey.id)
            .group_by(GatewayKey.app_id)
        )
    }
    added_at = dict(
        (
            await session.execute(
                select(AuditRecord.app_id, AuditRecord.when).where(AuditRecord.what == "app added")
            )
        ).all()
    )
    newest_months = (
        select(BudgetMonth.budget_id, BudgetMonth.spent_amount)
        .ext(distinct_on(BudgetMonth.budget_id))
        .order_by(BudgetMonth.budget_id, BudgetMonth.month_starts_on.desc())
        .subquery()
    )
    spent = dict(
        (
            await session.execute(
                select(Budget.app_id, func.sum(newest_months.c.spent_amount))
                .join(newest_months, newest_months.c.budget_id == Budget.id)
                .group_by(Budget.app_id)
            )
        ).all()
    )

    rows = []
    for app in apps:
        requests_7d, last_used = requests.get(app.id, (0, None))
        rows.append(
            {
                "id": app.id,
                "name": app.name,
                "status": _status(app, last_used or added_at.get(app.id), today),
                **_describe_key(keys.get(app.id)),
                "developers": developers.get(app.id, 0),
                "requests_7d": requests_7d,
                "spent": money_text(spent.get(app.id, Decimal(0))),
                "last_used": last_used,
            }
        )
    return rows
