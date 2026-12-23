"""Dashboard addresses for the Audit page. Admins only, and they only read."""
from datetime import date, datetime, time
from typing import Annotated

from fastapi import APIRouter, Query, Request
from sqlalchemy import func, select

from app.audit import ACTIONS, kind_of, sentence_for
from app.dashboard_errors import bad_request
from app.models import AuditRecord
from app.role_check import Admin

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
    before: Annotated[int | None, Query(le=2**31 - 1)] = None,  # the largest id there can be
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

    page = select(AuditRecord).where(*matches).order_by(AuditRecord.id.desc()).limit(PAGE_SIZE)
    if before is not None:
        page = page.where(AuditRecord.id < before)
    async with request.app.state.session_factory() as session:
        total = await session.scalar(select(func.count()).select_from(AuditRecord).where(*matches))
        records = (await session.scalars(page)).all()

    return {
        "records": [
            {
                "id": record.id,
                "when": record.when,
                "who": record.who,
                "kind": kind_of(record),
                "what": sentence_for(record),
                "from": record.old_value,
                "to": record.new_value,
            }
            for record in records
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
