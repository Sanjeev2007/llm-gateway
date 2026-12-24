"""Dashboard addresses for the Audit page. Admins only, and they only read."""
from datetime import date, datetime, time
from typing import Annotated

from fastapi import APIRouter, Query, Request
from sqlalchemy import func, select
from sqlalchemy.orm import aliased

from app.core.dashboard_errors import bad_request
from app.core.db import LARGEST_INTEGER
from app.models import App, AuditRecord
from app.services.audit import ACTIONS, describe_record, kind_of
from app.services.role_check import Admin

router = APIRouter(prefix="/audit")

PAGE_SIZE = 50
# The very first and last day there are can't be turned into the gateway's local time.
Day = Annotated[date | None, Query(ge=date(1, 1, 2), le=date(9999, 12, 30))]


@router.get("")
async def list_records(
    request: Request,
    admin: Admin,
    who: str | None = None,  # empty: the gateway, which is a record without a "who"
    kind: str | None = None,
    first_day: Annotated[Day, Query(alias="from")] = None,
    last_day: Annotated[Day, Query(alias="to")] = None,
    before: Annotated[int | None, Query(ge=1, le=LARGEST_INTEGER)] = None,
) -> dict:
    matches = []
    if who is not None:
        matches.append(AuditRecord.who == (who or None))  # "== None" becomes IS NULL
    if kind is not None:
        stored = [what for what, (of_kind, _) in ACTIONS.items() if of_kind == kind]
        if not stored:
            raise bad_request("kind: there is no such kind of change")
        matches.append(AuditRecord.what.in_(stored))
    # The days are in the gateway's own time zone, which is what astimezone() takes a plain time to be in.
    if first_day:
        matches.append(AuditRecord.when >= datetime.combine(first_day, time.min).astimezone())
    if last_day:
        matches.append(AuditRecord.when <= datetime.combine(last_day, time.max).astimezone())

    # The app's name and when the key was made come in the same query, so there's none per record.
    created = aliased(AuditRecord)  # the key's "key created" record
    page = (
        select(AuditRecord, App.name, created.when)
        .outerjoin(App, App.id == AuditRecord.app_id)
        .outerjoin(created, (created.key_id == AuditRecord.key_id) & (created.what == "key created"))
        .where(*matches)
        .order_by(AuditRecord.id.desc())
        .limit(PAGE_SIZE)
    )
    if before is not None:
        page = page.where(AuditRecord.id < before)
    async with request.app.state.session_factory() as session:
        total = await session.scalar(select(func.count()).select_from(AuditRecord).where(*matches))
        rows = (await session.execute(page)).all()

    return {
        "records": [
            describe_record(record, app_name, key_made_at) | {"kind": kind_of(record)}
            for record, app_name, key_made_at in rows
        ],
        "total": total,
    }


@router.get("/filters")
async def filter_choices(request: Request, admin: Admin) -> dict:
    async with request.app.state.session_factory() as session:
        names = (await session.scalars(select(AuditRecord.who).distinct().order_by(AuditRecord.who))).all()
    return {
        "who": [name for name in names if name is not None],
        "kinds": list(dict.fromkeys(kind for kind, _ in ACTIONS.values())),
        "gateway": None in names,
    }
