"""What's new since an open Live map last asked. Every open one asks every 3 seconds, so this has to stay quick."""
from itertools import groupby

from sqlalchemy import func, or_, select, true
from sqlalchemy.dialects.postgresql import aggregate_order_by, array_agg
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.clock import Clock
from app.models import AiProvider, GatewayKey, Request, RequestAttempt
from app.services.live_map import blocked_apps
from app.services.provider_health import provider_states
from app.services.request_queries import tried_at

SHOWN = 5  # the map draws no more at once
# How many IDs are awaited. They come back in the next question's address, which can't be endless.
MOST_RUNNING = 500
LAST_SAVED = 100  # far more than can be in the middle of being saved


async def _awaited(session: AsyncSession, last: int) -> list[int]:
    """The IDs up to `last` that the next question has to name. A request gets its ID when it starts, and is news
    when it's over, so one with a higher ID can be news before it.

    They're of the requests that run, and of the newest that aren't there: such a one is just being saved, behind
    one with a higher ID. Or it was undone, as when there's no budget for it, and then it never comes."""
    running = select(Request.id).where(Request.status == "started").order_by(Request.id.desc()).limit(MOST_RUNNING)
    newest = func.generate_series(func.greatest(last - LAST_SAVED, 0) + 1, last).column_valued("newest")
    missing = select(newest).where(~select(Request.id).where(Request.id == newest).exists())
    return [*await session.scalars(running), *await session.scalars(missing)]


async def _requests_over(
    session: AsyncSession, after: int, awaited: list[int], provider: str | None, model: str | None
) -> list[dict]:
    """The newest requests that are over since then, the oldest first. "providers" are those it went to, in order: one
    that was tried again straight away is there once. With a provider only requests that went there.

    With a model, one that didn't go to it has "no_dot". It's told all the same: a try that fails before any words
    loses its model, and the map counted it while it ran."""
    is_new = or_(Request.id > after, Request.id.in_(awaited))
    tried = (
        select(array_agg(aggregate_order_by(AiProvider.name, RequestAttempt.id)))
        .join(RequestAttempt, RequestAttempt.ai_provider_id == AiProvider.id)
        .where(RequestAttempt.request_id == Request.id)
        .scalar_subquery()
    )
    of_model = tried_at(provider, model) if model else true()
    newest = (
        select(Request.request_code, Request.status, GatewayKey.app_id, tried.label("tried"), of_model.label("dot"))
        .outerjoin(GatewayKey, GatewayKey.id == Request.gateway_key_id)
        .where(is_new, Request.status != "started", *([tried_at(provider)] if provider else []))
        # The picked model's first, so that others don't take their places.
        .order_by(*([of_model.desc()] if model else []), Request.id.desc())
        .limit(SHOWN)
    )
    return [
        {
            "code": request.request_code,
            "app_id": request.app_id,
            "providers": [name for name, _ in groupby(request.tried or [])],
            "status": request.status,
        }
        | ({} if request.dot else {"no_dot": True})
        for request in reversed((await session.execute(newest)).all())
    ]


async def describe_news(
    session_factory: async_sessionmaker[AsyncSession],
    clock: Clock,
    after: int | None,
    awaited: list[int],
    provider: str | None,
    model: str | None,
) -> dict:
    """What's new since the answer whose "last" and "awaited" these are. Without them no request is new: the next
    question starts from here."""
    async with session_factory() as session:
        # All queries see the database as it is at the first one. Otherwise a request that ends in between would be
        # in two answers, or in none.
        await session.connection(execution_options={"isolation_level": "REPEATABLE READ"})
        last = await session.scalar(select(func.coalesce(func.max(Request.id), 0)))
        now = clock.now()
        blocked = await session.execute(blocked_apps(now, provider))
        return {
            "last": last,
            "awaited": await _awaited(session, last),
            "requests": [] if after is None else await _requests_over(session, after, awaited, provider, model),
            "blocked": [{"app_id": app.app_id, "reason": app.reason} for app in blocked],
            "providers": await provider_states(session, now),
        }
