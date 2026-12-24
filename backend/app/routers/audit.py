"""Dashboard addresses for the Audit page. Admins only, and they only read."""
from datetime import date, datetime, time
from typing import Annotated

from fastapi import APIRouter, Query, Request
from sqlalchemy import func, select

from app.core.dashboard_errors import bad_request
from app.core.db import LARGEST_INTEGER
from app.models import ACTIONS, AuditRecord, DashboardUser
from app.services.audit import audit_rows, describe_record
from app.services.role_check import Admin

router = APIRouter(prefix="/audit")

PAGE_SIZE = 50
# The very first and last day there are can't be turned into the gateway's local time.
Day = Annotated[date | None, Query(ge=date(1, 1, 2), le=date(9999, 12, 30))]


@router.get("")
async def list_records(
    request: Request,
    admin: Admin,
    who: str | None = None,  # empty: the gateway, which is a record that nobody did
    kind: str | None = None,
    first_day: Annotated[Day, Query(alias="from")] = None,
    last_day: Annotated[Day, Query(alias="to")] = None,
    before: Annotated[int | None, Query(ge=1, le=LARGEST_INTEGER)] = None,
) -> dict:
    matches = []
    if who is not None:
        if who:
            done_by = select(DashboardUser.id).where(DashboardUser.username == who).scalar_subquery()
            matches.append(AuditRecord.done_by_id == done_by)
        else:
            matches.append(AuditRecord.done_by_id.is_(None))
    if kind is not None:
        actions = [action for action, (of_kind, _) in ACTIONS.items() if of_kind == kind]
        if not actions:
            raise bad_request("kind: there is no such kind of change")
        matches.append(AuditRecord.action.in_(actions))
    # The days are in the gateway's own time zone, which is what astimezone() takes a plain time to be in.
    if first_day:
        matches.append(AuditRecord.created_at >= datetime.combine(first_day, time.min).astimezone())
    if last_day:
        matches.append(AuditRecord.created_at <= datetime.combine(last_day, time.max).astimezone())

    page = audit_rows().where(*matches).order_by(AuditRecord.id.desc()).limit(PAGE_SIZE)
    if before is not None:
        page = page.where(AuditRecord.id < before)
    async with request.app.state.session_factory() as session:
        total = await session.scalar(select(func.count()).select_from(AuditRecord).where(*matches))
        rows = (await session.execute(page)).all()

    return {
        "records": [describe_record(row) | {"kind": ACTIONS[row.action][0]} for row in rows],
        "total": total,
    }


@router.get("/filters")
async def filter_choices(request: Request, admin: Admin) -> dict:
    async with request.app.state.session_factory() as session:
        everyone = (
            select(DashboardUser.username)
            .select_from(AuditRecord)
            .outerjoin(DashboardUser, DashboardUser.id == AuditRecord.done_by_id)
            .distinct()
            .order_by(DashboardUser.username)
        )
        names = (await session.scalars(everyone)).all()
    return {
        "who": [name for name in names if name is not None],
        "kinds": list(dict.fromkeys(kind for kind, _ in ACTIONS.values())),
        "gateway": None in names,
    }
