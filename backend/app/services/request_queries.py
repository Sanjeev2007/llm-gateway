"""What the Requests pages read: each saved request with its app and its attempts added up."""
from datetime import datetime, timedelta
import json

from sqlalchemy import ColumnElement, Label, Select, case, cast, func, or_, select, text, true
from sqlalchemy.dialects.postgresql import JSONB, aggregate_order_by, array_agg
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from app.core.search import contains
from app.models import AiProvider, App, AuditRecord, GatewayKey, Request, RequestAttempt, provider_id

# A request's attempts added up. The Requests and Usage pages both go by these.
ATTEMPT_SUMS = (
    func.sum(RequestAttempt.input_tokens).label("tokens_in"),
    func.sum(RequestAttempt.output_tokens).label("tokens_out"),
    func.sum(RequestAttempt.real_cost).label("real_cost"),
    func.sum(RequestAttempt.demo_cost).label("demo_cost"),
)


def counted(status: str) -> Label:
    """How many requests have this status, under its name. The Usage page and the Live map count with it."""
    return func.count().filter(Request.status == status).label(status)


# A request's reply time: from when it arrived until its reply. Empty while there's none.
TOOK = Request.replied_at - Request.created_at


def took_ms(took: timedelta | None) -> int | None:
    """A reply time as the dashboard gets it."""
    return None if took is None else round(took / timedelta(milliseconds=1))


def tried_at(provider: str) -> ColumnElement[bool]:
    """The requests that went to this provider: with a try there, whether or not it answered. The Usage page and the
    Live map both go by it."""
    # Its own name for the table, because a query with this may read the tries itself.
    there = aliased(RequestAttempt)
    return (
        select(there.id).where(there.request_id == Request.id, there.ai_provider_id == provider_id(provider)).exists()
    )


async def matches_search(session: AsyncSession, words: str) -> ColumnElement[bool]:
    """The one request with this ID. If none has it, every request with these words in its input or its reply."""
    # The ID is looked up on its own, so that the index on the codes finds it. A code is made in small letters.
    by_id = Request.request_code == words.lower()
    if await session.scalar(select(Request.id).where(by_id)):
        return by_id
    # The input is the JSON the app sent. There a quote or a line break is kept as \" or \n, and some apps send
    # every é or ₹ as a code, like \u20b9. So the words are looked for in each way of writing them.
    written = {words, json.dumps(words, ensure_ascii=False)[1:-1], json.dumps(words)[1:-1]}
    # PostgreSQL takes comparing a long text for cheap, and would then read every message in one process, which
    # takes twice as long. With no cost for starting helpers, it uses them. Until this transaction ends.
    await session.execute(text("SET LOCAL parallel_setup_cost = 0"))
    return or_(contains(Request.reply, words), *(contains(Request.prompt, form) for form in written))


def request_rows() -> Select:
    """One row per request: its app (none for a made-up key), its attempts added up and the model it asked for.

    The model is `asked_model`, unless PostgreSQL can't read the prompt: then the prompt comes as `unread_prompt`."""
    attempts = (
        select(
            *ATTEMPT_SUMS,
            # The provider tried last: the one that answered, or the one being waited for.
            array_agg(aggregate_order_by(AiProvider.name, RequestAttempt.id.desc()))[1].label("provider"),
        )
        .join(AiProvider, AiProvider.id == RequestAttempt.ai_provider_id)
        .where(RequestAttempt.request_id == Request.id)
        .lateral()
    )
    # The model the app asked for is only in the saved prompt. It's read only for a request that reached a provider,
    # whose prompt the gateway could read. A refused one may be any text, and PostgreSQL stops with an error on text
    # nested deeply enough.
    no_provider = attempts.c.provider.is_(None)
    readable = func.pg_input_is_valid(Request.prompt, "jsonb")
    asked_model = case((no_provider, None), (readable, cast(Request.prompt, JSONB)["model"].astext))
    # The gateway takes some JSON that PostgreSQL doesn't (NaN, \u0000, half an emoji, a BOM in front). Only then is
    # the prompt itself read, so that the list normally carries none.
    unread_prompt = case((no_provider, None), (~readable, Request.prompt))
    return (
        select(
            Request.request_code,
            Request.status,
            Request.status_reason,
            Request.created_at,
            TOOK.label("took"),
            App.id.label("app_id"),
            App.name.label("app_name"),
            App.is_deleted.label("app_deleted"),
            *attempts.c,
            asked_model.label("asked_model"),
            unread_prompt.label("unread_prompt"),
        )
        .outerjoin(GatewayKey, GatewayKey.id == Request.gateway_key_id)
        .outerjoin(App, App.id == GatewayKey.app_id)
        .join(attempts, true())  # always one row, of empty values when there's no attempt
    )


async def was_marked_down(session: AsyncSession, provider: str, when: datetime) -> bool:
    """Whether the outage switch had this provider down then, going by the audit."""
    newest = await session.scalar(
        select(AuditRecord.action)
        .where(
            AuditRecord.action.in_(("provider_marked_down", "provider_marked_up")),
            AuditRecord.ai_provider_id == provider_id(provider),
            AuditRecord.created_at <= when,
        )
        # The last one saved. Two switches at the same moment can have their times the wrong way round, never their ids.
        .order_by(AuditRecord.id.desc())
        .limit(1)
    )
    return newest == "provider_marked_down"
