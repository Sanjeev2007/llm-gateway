"""The audit: who changed what, and when."""
from datetime import datetime

from sqlalchemy import Row, ScalarSelect, Select, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from app.core.errors import provider_label
from app.models import ACTIONS, AiProvider, App, AuditRecord, DashboardUser, Developer, GatewayKey


def audit_rows() -> Select:
    """Records with the names they point at, as they are now. All in one query, so there's none per record."""
    done_by, done_to = aliased(DashboardUser), aliased(DashboardUser)
    return (
        select(
            AuditRecord.id,
            AuditRecord.created_at,
            AuditRecord.action,
            AuditRecord.old_value,
            AuditRecord.new_value,
            done_by.username.label("done_by"),
            done_to.username.label("person"),
            App.name.label("app"),
            AiProvider.name.label("provider"),
            Developer.name.label("developer"),
            Developer.email,
            GatewayKey.created_at.label("key_made_at"),
        )
        .outerjoin(done_by, done_by.id == AuditRecord.done_by_id)
        .outerjoin(done_to, done_to.id == AuditRecord.done_to_id)
        .outerjoin(App, App.id == AuditRecord.app_id)
        .outerjoin(AiProvider, AiProvider.id == AuditRecord.ai_provider_id)
        .outerjoin(Developer, Developer.id == AuditRecord.developer_id)
        .outerjoin(GatewayKey, GatewayKey.id == AuditRecord.gateway_key_id)
    )


def describe_record(row: Row) -> dict:
    """A row of audit_rows() as the dashboard reads it: `what` is the sentence, not what's stored."""
    made = ""
    if row.key_made_at:
        local = row.key_made_at.astimezone()  # the gateway's own time zone, like the dates of a custom timeframe
        made = f"{local.day} {local:%b %Y, %H:%M}"
    return {
        "id": row.id,
        "when": row.created_at,
        "who": row.done_by,
        # Names go in as values of format(), so a "{" in one is only text.
        "what": ACTIONS[row.action][1].format(
            person=row.person,
            app=row.app,
            provider=provider_label(row.provider),
            developer=row.developer,
            email=row.email,
            made=made,
        ),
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
