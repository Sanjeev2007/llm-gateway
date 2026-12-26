"""Dashboard addresses for the Requests pages."""
from decimal import Decimal
import json
from typing import Annotated, Literal

from fastapi import APIRouter, Query, Request
from sqlalchemy import ColumnElement, Row, select, tuple_
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dashboard_errors import bad_request, not_found
from app.core.db import LARGEST_INTEGER, PositiveInteger
from app.core.errors import provider_label
from app.core.paging import PAGE_SIZE, ROWS_TO_READ, first_page
from app.core.search import Search
from app.core.settings import ModelPrice, Settings
from app.core.text import clean_text, money_text
from app.models import AiProvider, GatewayKey, RequestAttempt
from app.models import Request as SavedRequest
from app.schemas.budgets import PROVIDERS
from app.schemas.chat_format import text_of
from app.schemas.providers import Model
from app.services.keys import key_start
from app.services.request_queries import (
    COUNT_LIMIT,
    app_groups,
    how_many,
    matches_search,
    of_app,
    of_provider,
    provider_groups,
    request_rows,
    took_ms,
    was_marked_down,
)

router = APIRouter(prefix="/requests")

Status = Literal["done", "failed", "refused", "started"]


def _sent_body(prompt: str) -> object:
    """The saved prompt as the gateway read it. None when it isn't JSON."""
    try:
        return json.loads(prompt.removeprefix("\ufeff"))  # the gateway reads past a BOM, so this does too
    except (ValueError, RecursionError):
        return None


def _could_exist(request_code: str) -> bool:
    """No request's code has a zero byte, and the database can't even look for one."""
    return "\x00" not in request_code


def _asked_provider(row: Row, settings: Settings) -> str | None:
    """The provider of the model the app asked for. None when that can't be told."""
    asked = row.asked_model
    if row.unread_prompt is not None:
        body = _sent_body(row.unread_prompt)
        asked = body.get("model") if isinstance(body, dict) else None
    model = settings.models.get(asked.strip()) if isinstance(asked, str) else None
    return model.provider if model else None


def _summary(row: Row, settings: Settings) -> dict:
    """What the list and a request's page both show."""
    return {
        "request_id": row.request_code,
        "app": None if row.app_id is None else {"name": row.app_name, "deleted": row.app_deleted},
        "status": row.status,
        "reason": row.status_reason,
        # The provider that answered isn't the one the app asked for.
        "backup": _asked_provider(row, settings) not in (None, row.provider),
        "real_cost": money_text(row.real_cost),
        "demo_cost": money_text(row.demo_cost),
        "took_ms": took_ms(row.took),
        "sent_at": row.created_at,
    }


async def _narrowed(session: AsyncSession, search: str, status: Status | None) -> list[ColumnElement[bool]]:
    """What a request has to meet for the search and the status pick. Nothing without either."""
    conditions = [await matches_search(session, search)] if search else []
    if status is not None:
        conditions.append(SavedRequest.status == status)
    return conditions


@router.get("")
async def list_requests(
    request: Request,
    search: Search = "",
    status: Status | None = None,
    before: str | None = None,
    # One group of the grouped list: an app or a provider, and "none" for the requests that have none.
    app: PositiveInteger | Literal["none"] | None = None,
    provider: Literal[PROVIDERS + ("none",)] | None = None,
    model: Model = None,  # one of that provider's, when grouped by model
) -> dict:
    settings = request.app.state.settings
    newest_first = SavedRequest.created_at.desc(), SavedRequest.request_code.desc()
    async with request.app.state.session_factory() as session:
        conditions = await _narrowed(session, search, status)
        if app is not None:
            conditions.append(of_app(None if app == "none" else app))
        if provider is not None:
            conditions.append(of_provider(None if provider == "none" else provider, model))
        if before is not None:
            last_shown = select(SavedRequest.created_at).where(SavedRequest.request_code == before)
            sent_at = await session.scalar(last_shown) if _could_exist(before) else None
            if sent_at is None:
                raise bad_request("before: there is no such request")
            # Older than the last row shown, or sent at the same moment with a smaller code.
            conditions.append(tuple_(SavedRequest.created_at, SavedRequest.request_code) < (sent_at, before))
        # The first page also says how many there are, so it reads on that far. One look through the requests finds
        # both. Only their ids: the rows themselves are read for the page alone.
        to_read = COUNT_LIMIT if before is None else ROWS_TO_READ
        query = select(SavedRequest.id).where(*conditions).order_by(*newest_first).limit(to_read)
        found = (await session.scalars(query)).all()
        page = request_rows().where(SavedRequest.id.in_(found[:ROWS_TO_READ])).order_by(*newest_first)
        rows, more = first_page((await session.execute(page)).all())
    return (how_many(len(found)) if before is None else {}) | {
        "price_list": settings.price_list,
        "more": more,
        "requests": [
            _summary(row, settings) | {"tokens_in": row.tokens_in, "tokens_out": row.tokens_out}
            for row in rows
        ],
    }


# Before "/{request_code}", which would take it for a request's ID. No request's ID is a single word.
@router.get("/groups")
async def list_groups(
    request: Request,
    by: Literal["app", "provider", "model"],
    search: Search = "",
    status: Status | None = None,
    show: Annotated[int, Query(ge=1, le=LARGEST_INTEGER)] = PAGE_SIZE,  # how many apps
) -> dict:
    async with request.app.state.session_factory() as session:
        conditions = await _narrowed(session, search, status)
        if by != "app":
            rows, more = await provider_groups(session, conditions, by == "model"), False
            groups = [{name: value for name, value in row._mapping.items() if name != "of_all"} for row in rows]
        else:
            rows, more = await app_groups(session, conditions, show)
            groups = [
                {
                    "app": None if row.id is None else {"id": row.id, "name": row.name, "deleted": row.is_deleted},
                    "requests": row.requests,
                }
                for row in rows
            ]
    counted = how_many(int(rows[0].of_all) if rows else 0)
    return counted | {"price_list": request.app.state.settings.price_list, "more": more, "groups": groups}


def _messages(prompt: str) -> list[dict[str, str]] | None:
    """The saved prompt as messages with their roles. None when it can't be read so: a refused one may be any text."""
    try:
        sent = [(message["role"], message["content"]) for message in _sent_body(prompt)["messages"]]
    except (LookupError, TypeError):
        return None
    messages = []
    for role, content in sent:
        words = text_of(content)
        # No words from something that isn't empty text: a picture, say, which mustn't just vanish.
        if not isinstance(role, str) or (content != "" and not words):
            return None
        # JSON can spell characters that can't be sent on, like half of a pair.
        messages.append({"role": clean_text(role), "content": clean_text(words)})
    return messages or None


def _split(
    price: ModelPrice | None, attempt: RequestAttempt, cost: Decimal | None
) -> tuple[Decimal | None, Decimal | None]:
    """The input's and the output's share of an attempt's cost. None for both when this price doesn't give that cost."""
    if price is None or cost is None or attempt.input_tokens is None:
        return None, None
    shares = price.cost(attempt.input_tokens, 0), price.cost(0, attempt.output_tokens)
    return shares if sum(shares) == cost else (None, None)


def _amounts(tokens: int | None, real: Decimal | None, demo: Decimal | None) -> dict:
    return {"tokens": tokens, "real": money_text(real), "demo": money_text(demo)}


def _attempt(attempt: RequestAttempt, provider: str, settings: Settings) -> dict:
    # The real prices are on the attempt. Demo prices aren't, so they're the settings' of now.
    real_price = None
    if attempt.input_price_per_million is not None:
        real_price = ModelPrice(attempt.input_price_per_million, attempt.output_price_per_million)
    model = settings.models.get(attempt.model_name)
    real_in, real_out = _split(real_price, attempt, attempt.real_cost)
    demo_in, demo_out = _split(model and model.demo_price, attempt, attempt.demo_cost)
    tokens = None if attempt.input_tokens is None else attempt.input_tokens + attempt.output_tokens
    return {
        "provider": provider,
        "model": attempt.model_name,
        "failed": attempt.is_failed,
        "failure_kind": attempt.failure_kind,
        "error": attempt.error_message,
        "running": attempt.ended_at is None,
        "input": _amounts(attempt.input_tokens, real_in, demo_in),
        "output": _amounts(attempt.output_tokens, real_out, demo_out),
        "total": _amounts(tokens, attempt.real_cost, attempt.demo_cost),
    }


@router.get("/{request_code}")
async def open_request(request_code: str, request: Request) -> dict:
    settings = request.app.state.settings
    one = (
        request_rows()
        .add_columns(SavedRequest.id, SavedRequest.prompt, SavedRequest.reply, GatewayKey)
        .where(SavedRequest.request_code == request_code)
    )
    async with request.app.state.session_factory() as session:
        row = (await session.execute(one)).one_or_none() if _could_exist(request_code) else None
        if row is None:
            raise not_found("There is no such request")
        tries = (
            select(RequestAttempt, AiProvider.name)
            .join(AiProvider, AiProvider.id == RequestAttempt.ai_provider_id)
            .where(RequestAttempt.request_id == row.id)
            .order_by(RequestAttempt.id)
        )
        attempts = (await session.execute(tries)).all()
        summary = _summary(row, settings)
        backup_reason = None
        if summary["backup"]:
            asked = _asked_provider(row, settings)
            if attempts[0].name == asked:
                backup_reason = f"{provider_label(asked)} failed"
            # As it was when the first try began: the gateway looks at the switch after the request has arrived.
            elif await was_marked_down(session, asked, attempts[0].RequestAttempt.created_at):
                backup_reason = f"{provider_label(asked)} was marked down"

    key = row.GatewayKey  # None for a made-up key
    messages = _messages(row.prompt)
    return summary | {
        "app": summary["app"] and {"id": row.app_id} | summary["app"],
        "key_start": key and key_start(key),
        "key_cancelled": bool(key and key.is_cancelled),
        "backup_reason": backup_reason,
        "messages": messages,
        "prompt": row.prompt if messages is None else None,
        "reply": row.reply,
        "parts": [_attempt(attempt, provider, settings) for attempt, provider in attempts],
    }
