"""What the Requests pages read: each saved request with its app and its attempts added up."""
from collections.abc import Sequence
from datetime import datetime, timedelta
import json

from sqlalchemy import ColumnElement, Label, Row, Select, and_, case, cast, exists, false, func, or_, select, text, true
from sqlalchemy.dialects.postgresql import JSONB, aggregate_order_by, array_agg
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from app.core.errors import LIMIT_REASONS, PROVIDER_LABELS, bad_request, both_providers_down, budget_reasons
from app.core.search import contains, field_conditions
from app.models import AiProvider, App, AuditRecord, GatewayKey, Request, RequestAttempt, provider_id
from app.services.app_list import has_developer

# A request's attempts added up. The Requests and Usage pages both go by these.
ATTEMPT_SUMS = (
    func.sum(RequestAttempt.input_tokens).label("tokens_in"),
    func.sum(RequestAttempt.output_tokens).label("tokens_out"),
    func.sum(RequestAttempt.real_cost).label("real_cost"),
    func.sum(RequestAttempt.demo_cost).label("demo_cost"),
)


# The refusals that come after the gateway has read what was sent, so their prompts are known to be a request. Any
# other refused one may be any text.
READ_BEFORE_REFUSED = (
    *LIMIT_REASONS,
    both_providers_down().reason,
    *(reason for provider in PROVIDER_LABELS for reason in budget_reasons(provider)),
)


def counted(status: str) -> Label:
    """How many requests have this status, under its name. The Usage page and the Live map count with it."""
    return func.count().filter(Request.status == status).label(status)


# A request's reply time: from when it arrived until its reply. Empty while there's none.
TOOK = Request.replied_at - Request.created_at


def took_ms(took: timedelta | None) -> int | None:
    """A reply time as the dashboard gets it."""
    return None if took is None else round(took / timedelta(milliseconds=1))


def tries_at(tries, provider: str | None, model: str | None = None) -> list[ColumnElement[bool]]:
    """What a try meets that was made at this provider and by this model. None given: any. A try that failed before
    any words has no model, so it's no model's."""
    return ([tries.ai_provider_id == provider_id(provider)] if provider else []) + (
        [tries.model_name == model] if model else []
    )


def tried_at(provider: str | None, model: str | None = None) -> ColumnElement[bool]:
    """The requests that went to this provider or model: with such a try, whether or not it answered. The Usage page,
    the Live map and the search's `provider:` all go by it."""
    # Its own name for the table, because a query with this may read the tries itself.
    there = aliased(RequestAttempt)
    return select(there.id).where(there.request_id == Request.id, *tries_at(there, provider, model)).exists()


def _sent_with_a_key_of(apps: ColumnElement[bool]) -> ColumnElement[bool]:
    """A request sent with a key of one of these apps, cancelled keys too."""
    keys = select(GatewayKey.id).join(App, App.id == GatewayKey.app_id).where(apps)
    # Not tied to an app or a key of the query around it, which may have both.
    return Request.gateway_key_id.in_(keys.correlate(None))


def of_app(app_id: int | None) -> ColumnElement[bool]:
    """A request of this app. None: of no app, because its key was made up."""
    return Request.gateway_key_id.is_(None) if app_id is None else _sent_with_a_key_of(App.id == app_id)


def _in_messages(words: str) -> ColumnElement[bool]:
    """A request with these words in its input or its reply."""
    # The input is the JSON the app sent. There a quote or a line break is kept as \" or \n, and some apps send
    # every é or ₹ as a code, like \u20b9. So the words are looked for in each way of writing them.
    written = {words, json.dumps(words, ensure_ascii=False)[1:-1], json.dumps(words)[1:-1]}
    return or_(contains(Request.reply, words), *(contains(Request.prompt, form) for form in written))


# What the search box takes beside words: the app a request came from, by its name or a developer who is on it now,
# and a provider it was tried at. A provider's shown name holds its short one too: "Northwind AI", "northwind".
SEARCH_FIELDS = {
    "app": lambda words: _sent_with_a_key_of(contains(App.name, words)),
    "developer": lambda words: _sent_with_a_key_of(has_developer(words)),
    "provider": lambda words: or_(
        false(), *(tried_at(name) for name, label in PROVIDER_LABELS.items() if words.lower() in label.lower())
    ),
}


async def matches_search(session: AsyncSession, search: str) -> ColumnElement[bool]:
    """The one request with this ID. If none has it, every request that meets all of the search: its fields, and
    the words beside them in its input or its reply."""
    # The ID is looked up on its own, so that the index on the codes finds it. A code is made in small letters.
    by_id = Request.request_code == search.lower()
    if await session.scalar(select(Request.id).where(by_id)):
        return by_id
    # PostgreSQL takes comparing a long text for cheap, and would then read every message in one process, which
    # takes twice as long. With no cost for starting helpers, it uses them. Until this transaction ends.
    await session.execute(text("SET LOCAL parallel_setup_cost = 0"))
    return and_(true(), *field_conditions(search, SEARCH_FIELDS, _in_messages))


# How far the list counts what it found. From there on it's "1,000+": counting all of a big search would take longer
# than finding it.
COUNT_LIMIT = 1000


def how_many(found: int) -> dict:
    """The number of requests found, as the list says it."""
    return {"count": min(found, COUNT_LIMIT), "count_is_more": found >= COUNT_LIMIT}


def _tries(*columns) -> Select:
    """These columns of the attempts of the request of the query around it."""
    return (
        select(*columns)
        .select_from(RequestAttempt)
        .join(AiProvider, AiProvider.id == RequestAttempt.ai_provider_id)
        .where(RequestAttempt.request_id == Request.id)
    )


# The provider tried last: the one that answered, or the one being waited for. None without a try.
LAST_PROVIDER = array_agg(aggregate_order_by(AiProvider.name, RequestAttempt.id.desc()))[1]
LAST_MODEL = array_agg(aggregate_order_by(RequestAttempt.model_name, RequestAttempt.id.desc()))[1]


def _is_last(attempt) -> ColumnElement[bool]:
    """True of the try made last for its request, told by there being none later: PostgreSQL can join on that. Working
    out LAST_PROVIDER for every request instead took over 1 s on 100,000 of them."""
    later = aliased(RequestAttempt)
    return ~exists().where(later.request_id == attempt.request_id, later.id > attempt.id)


def of_provider(name: str | None, model: str | None = None) -> ColumnElement[bool]:
    """A request whose provider, the one tried last, is this one. None: no provider was tried. With a model, that
    try's model is this one too, and an empty name, which no model has, is a try without one."""
    last = aliased(RequestAttempt)
    of_request = exists().where(last.request_id == Request.id)
    if name is None:
        return ~of_request
    of_last = [last.ai_provider_id == provider_id(name), _is_last(last)]
    if model is not None:
        of_last.append(last.model_name == model if model else last.model_name.is_(None))
    return of_request.where(*of_last)


# In a grouped query: the groups' counts added up. It's worked out before the limit, so groups left out count too.
OF_ALL = func.sum(func.count()).over().label("of_all")


async def app_groups(
    session: AsyncSession, conditions: list[ColumnElement[bool]], show: int
) -> tuple[Sequence[Row], bool]:
    """The first `show` apps with how many of these requests each sent, the most first. One row without an app is
    all made-up keys together. Each row also has `of_all`, the requests of every app, shown or not. And whether there
    are more apps behind these.

    Always from the start: the counts change, so a later page could miss an app that has moved up meanwhile."""
    count = func.count().label("requests")
    query = (
        select(App.id, App.name, App.is_deleted, count, OF_ALL)
        .select_from(Request)
        .outerjoin(GatewayKey, GatewayKey.id == Request.gateway_key_id)
        .outerjoin(App, App.id == GatewayKey.app_id)
        .where(*conditions)
        .group_by(App.id)
        .order_by(count.desc(), func.lower(App.name), App.id)
        .limit(show + 1)  # one more than shown, to tell if there's more
    )
    rows = (await session.execute(query)).all()
    return rows[:show], len(rows) > show


async def provider_groups(
    session: AsyncSession, conditions: list[ColumnElement[bool]], by_model: bool = False
) -> Sequence[Row]:
    """How many of these requests each provider has, the most first, or each model of each provider. No provider:
    those no provider was tried for. No model: none was tried, or the last try failed before any words. Each row also
    has `of_all`, the requests of all of them."""
    count = func.count().label("requests")
    groups = [AiProvider.name.label("provider")]
    if by_model:
        groups.append(RequestAttempt.model_name.label("model"))
    query = (
        select(*groups, count, OF_ALL)
        .select_from(Request)
        .outerjoin(RequestAttempt, and_(RequestAttempt.request_id == Request.id, _is_last(RequestAttempt)))
        .outerjoin(AiProvider, AiProvider.id == RequestAttempt.ai_provider_id)
        .where(*conditions)
        .group_by(*groups)
        .order_by(count.desc(), *groups)
    )
    return (await session.execute(query)).all()


def _default_model_then() -> ColumnElement[str]:
    """The app's default model when the request arrived, going by the audit: the request doesn't save it. Empty for
    a made-up key."""
    # The changes are few, and read once for all the rows. Looked up row by row, PostgreSQL goes through the whole
    # audit for an app that never changed its default.
    changes = (
        select(AuditRecord.id, AuditRecord.app_id, AuditRecord.old_value, AuditRecord.new_value, AuditRecord.created_at)
        .where(AuditRecord.action == "default_model_changed")
        .cte("default_changes")
        .prefix_with("MATERIALIZED")
    )
    of_app_then = changes.c.app_id == App.id
    # By id and not by time: see was_marked_down.
    set_before = (
        select(changes.c.new_value)
        .where(of_app_then, changes.c.created_at <= Request.created_at)
        .order_by(changes.c.id.desc())
        .limit(1)
    )
    # Before the first change it was what that one changed from, and with no change at all it's still today's.
    changed_later = (
        select(changes.c.old_value)
        .where(of_app_then, changes.c.created_at > Request.created_at)
        .order_by(changes.c.id)
        .limit(1)
    )
    return func.coalesce(set_before.scalar_subquery(), changed_later.scalar_subquery(), App.default_model_name)


def request_rows() -> Select:
    """One row per request: its app (none for a made-up key), its attempts added up, the model it asked for and the
    app's default model of then.

    The model is `asked_model`, unless PostgreSQL can't read the prompt: then the prompt comes as `unread_prompt`."""
    attempts = _tries(*ATTEMPT_SUMS, LAST_PROVIDER.label("provider"), LAST_MODEL.label("model")).lateral()
    # The model the app asked for is only in the saved prompt. It's read only for a request whose prompt the gateway
    # could read: one that reached a provider, or was refused after that. PostgreSQL stops with an error on text
    # nested deeply enough.
    was_read = func.coalesce(
        or_(
            attempts.c.provider.is_not(None),
            Request.status_reason.in_(READ_BEFORE_REFUSED),
            Request.status_reason.startswith(bad_request("unknown model ").reason),
        ),
        false(),
    )
    readable = func.pg_input_is_valid(Request.prompt, "jsonb")
    asked_model = case((~was_read, None), (readable, cast(Request.prompt, JSONB)["model"].astext))
    # The gateway takes some JSON that PostgreSQL doesn't (NaN, \u0000, half an emoji, a BOM in front). Only then is
    # the prompt itself read, so that the list normally carries none.
    unread_prompt = case((~was_read, None), (~readable, Request.prompt))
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
            was_read.label("was_read"),
            asked_model.label("asked_model"),
            unread_prompt.label("unread_prompt"),
            _default_model_then().label("default_then"),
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
