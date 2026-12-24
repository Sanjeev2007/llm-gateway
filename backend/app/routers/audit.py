"""Dashboard addresses for the Audit page. Admins only, and they only read."""
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Query, Request
from sqlalchemy import func, select

from app.core.dashboard_errors import bad_request
from app.core.db import LARGEST_INTEGER
from app.core.paging import ROWS_TO_READ, first_page
from app.core.search import Search, contains
from app.core.timeframe import timeframe_or
from app.models import ACTIONS, AuditRecord, DashboardUser
from app.services.audit import audit_rows, describe_record
from app.services.role_check import Admin

router = APIRouter(prefix="/audit")


@router.get("")
async def list_records(
    request: Request,
    admin: Admin,
    who: str | None = None,  # empty: the gateway, which is a record that nobody did
    kind: str | None = None,
    search: Search = "",  # any part of the sentence shown as "What"
    span: tuple[datetime, datetime] = timeframe_or("week"),
    before: Annotated[int | None, Query(ge=1, le=LARGEST_INTEGER)] = None,
) -> dict:
    start, end = span
    matches = [AuditRecord.created_at >= start, AuditRecord.created_at <= end]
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

    rows = audit_rows()
    if search:
        matches.append(contains(rows.selected_columns.what, search))
    found = rows.where(*matches)

    page = found.order_by(AuditRecord.id.desc()).limit(ROWS_TO_READ)
    if before is not None:
        page = page.where(AuditRecord.id < before)
    async with request.app.state.session_factory() as session:
        total = await session.scalar(select(func.count()).select_from(found.subquery()))
        shown, more = first_page((await session.execute(page)).all())

    return {
        "records": [describe_record(row) | {"kind": ACTIONS[row.action][0]} for row in shown],
        "total": total,
        "more": more,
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
