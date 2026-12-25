"""The audit: who changed what, and when."""
from datetime import datetime
import os
from string import Formatter

from sqlalchemy import ColumnElement, Row, ScalarSelect, Select, case, func, literal, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from app.core.errors import PROVIDER_LABELS
from app.models import ACTIONS, AiProvider, App, AuditRecord, DashboardUser, Developer, GatewayKey


def _time_zone() -> str:
    """The name of the gateway's own time zone, so that the database writes a time as the gateway's clock shows it."""
    return os.environ.get("TZ") or os.path.realpath("/etc/localtime").partition("zoneinfo/")[2] or "UTC"


def _sentence(template: str, values: dict[str, ColumnElement]) -> ColumnElement[str]:
    """A template of ACTIONS, put together by the database. A "{" in a name is only text."""
    parts = []
    for words, field, _, _ in Formatter().parse(template):
        parts.append(literal(words))
        if field:
            parts.append(values[field])
    return func.concat(*parts)


def audit_rows() -> Select:
    """Records with `what`, the sentence the dashboard shows, made with the names as they are now.

    All in one query, so there's none per record. The database makes the sentence, so a search can look in it.
    """
    done_by, done_to = aliased(DashboardUser), aliased(DashboardUser)
    made = func.timezone(_time_zone(), GatewayKey.created_at)
    # What goes in each {} of a template.
    values = {
        "person": done_to.username,
        "app": App.name,
        "provider": case(PROVIDER_LABELS, value=AiProvider.name, else_=AiProvider.name),
        "developer": Developer.name,
        "email": Developer.email,
        "made": func.to_char(made, "FMDD Mon YYYY, HH24:MI"),  # as in "3 Dec 2026, 09:05"
    }
    what = case(*[(AuditRecord.action == action, _sentence(words, values)) for action, (_, words) in ACTIONS.items()])
    return (
        select(
            AuditRecord.id,
            AuditRecord.created_at,
            AuditRecord.action,
            AuditRecord.old_value,
            AuditRecord.new_value,
            done_by.username.label("done_by"),
            what.label("what"),
        )
        .outerjoin(done_by, done_by.id == AuditRecord.done_by_id)
        .outerjoin(done_to, done_to.id == AuditRecord.done_to_id)
        .outerjoin(App, App.id == AuditRecord.app_id)
        .outerjoin(AiProvider, AiProvider.id == AuditRecord.ai_provider_id)
        .outerjoin(Developer, Developer.id == AuditRecord.developer_id)
        .outerjoin(GatewayKey, GatewayKey.id == AuditRecord.gateway_key_id)
    )


def describe_record(row: Row) -> dict:
    """A row of audit_rows() as the dashboard reads it."""
    return {
        "id": row.id,
        "when": row.created_at,
        "who": row.done_by,
        "what": row.what,
        "from": row.old_value,
        "to": row.new_value,
    }


def add_audit_record(
    session: AsyncSession,
    *,
    done_by_id: int | None,
    action: str,
    when: datetime,
    done_to_id: int | None = None,
    developer_id: int | None = None,
    app_id: int | None = None,
    ai_provider_id: int | ScalarSelect[int] | None = None,
    gateway_key_id: int | None = None,
    old_value: str | None = None,
    new_value: str | None = None,
) -> None:
    """Add a record to the caller's transaction, so the change and its record save together or not at all.

    `done_by_id` is empty when no person did it.
    """
    session.add(
        AuditRecord(
            done_by_id=done_by_id,
            done_to_id=done_to_id,
            developer_id=developer_id,
            app_id=app_id,
            ai_provider_id=ai_provider_id,
            gateway_key_id=gateway_key_id,
            action=action,
            old_value=old_value,
            new_value=new_value,
            created_at=when,
        )
    )
