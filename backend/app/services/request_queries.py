"""What the Requests pages read: each saved request with its app and its parts added up."""
from datetime import datetime

from sqlalchemy import Select, case, cast, func, select, true
from sqlalchemy.dialects.postgresql import JSONB, aggregate_order_by, array_agg
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import App, AuditRecord, GatewayKey, Part, Request


def request_rows() -> Select:
    """One row per request: its app (none for a made-up key), its parts added up and the model it asked for.

    The model is `asked_model`, unless PostgreSQL can't read the prompt: then the prompt comes as `unread_prompt`."""
    parts = (
        select(
            func.sum(Part.tokens_in).label("tokens_in"),
            func.sum(Part.tokens_out).label("tokens_out"),
            func.sum(Part.real_cost).label("real_cost"),
            func.sum(Part.demo_cost).label("demo_cost"),
            # The provider tried last: the one that answered, or the one being waited for.
            array_agg(aggregate_order_by(Part.company, Part.id.desc()))[1].label("provider"),
        )
        .where(Part.request_id == Request.request_id)
        .lateral()
    )
    # The model the app asked for is only in the saved prompt. It's read only for a request that reached a provider,
    # whose prompt the gateway could read. A refused one may be any text, and PostgreSQL stops with an error on text
    # nested deeply enough.
    no_provider = parts.c.provider.is_(None)
    readable = func.pg_input_is_valid(Request.prompt, "jsonb")
    asked_model = case((no_provider, None), (readable, cast(Request.prompt, JSONB)["model"].astext))
    # The gateway takes some JSON that PostgreSQL doesn't (NaN, \u0000, half an emoji, a BOM in front). Only then is
    # the prompt itself read, so that the list normally carries none.
    unread_prompt = case((no_provider, None), (~readable, Request.prompt))
    return (
        select(
            Request.request_id,
            Request.status,
            Request.reason,
            Request.sent_at,
            Request.received_at,
            App.id.label("app_id"),
            App.name.label("app_name"),
            App.is_deleted.label("app_deleted"),
            *parts.c,
            asked_model.label("asked_model"),
            unread_prompt.label("unread_prompt"),
        )
        .outerjoin(GatewayKey, GatewayKey.id == Request.key_id)
        .outerjoin(App, App.id == GatewayKey.app_id)
        .join(parts, true())  # always one row, of empty values when there's no part
    )


async def was_marked_down(session: AsyncSession, provider: str, when: datetime) -> bool:
    """Whether the outage switch had this provider down then, going by the audit."""
    newest = await session.scalar(
        select(AuditRecord.what)
        .where(
            AuditRecord.what.in_(("company marked down", "company marked up")),
            AuditRecord.company == provider,
            AuditRecord.when <= when,
        )
        # The last one saved. Two switches at the same moment can have their times the wrong way round, never their ids.
        .order_by(AuditRecord.id.desc())
        .limit(1)
    )
    return newest == "company marked down"
