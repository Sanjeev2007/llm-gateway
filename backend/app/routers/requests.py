"""Dashboard addresses for the Requests pages."""
from collections.abc import Sequence
from datetime import datetime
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
from app.models import AiProvider, GatewayKey, RequestAttempt, RequestCheck
from app.models import Request as SavedRequest
from app.schemas.budgets import PROVIDERS
from app.schemas.chat_format import text_of
from app.schemas.providers import Model
from app.services.crash_recovery import CRASH_REASON
from app.services.keys import key_start, show_request_key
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
from app.services.role_check import Admin

router = APIRouter(prefix="/requests")

Status = Literal["done", "failed", "refused", "started"]

# Why a try didn't answer, after the provider's name. One per failure kind.
WHAT_HAPPENED = {
    "hiccup": "had a small hiccup",
    "too_fast": "had too many requests",
    "out_of_money": "is out of money",
    "written_wrong": "couldn't read the request",
    "silent": "went silent",
    "key_refused": "refused our key",
}


def _sent_body(prompt: str) -> object:
    """The saved prompt as the gateway read it. None when it isn't JSON."""
    try:
        return json.loads(prompt.removeprefix("\ufeff"))  # the gateway reads past a BOM, so this does too
    except (ValueError, RecursionError):
        return None


def _could_exist(request_code: str) -> bool:
    """No request's code has a zero byte, and the database can't even look for one."""
    return "\x00" not in request_code


def _row_body(row: Row) -> object:
    """What was sent, as far as a list's row knows it: enough to say which model was asked for. None for a request
    whose prompt the gateway may not have been able to read."""
    if row.unread_prompt is not None:
        return _sent_body(row.unread_prompt)
    if not row.was_read:
        return None
    return {} if row.asked_model is None else {"model": row.asked_model}


def _asked_model(row: Row, body: object) -> tuple[object, bool]:
    """The model that was asked for, and whether that was the app's default because the request named none.
    (None, False) when that can't be told."""
    if not isinstance(body, dict):
        return None, False
    if "model" in body:
        return body["model"], False
    return row.default_then, row.default_then is not None


def _provider_of(model: object, settings: Settings) -> str | None:
    known = settings.models.get(model.strip()) if isinstance(model, str) else None
    return known.provider if known else None


def _summary(row: Row, settings: Settings, body: object) -> dict:
    """What the list and a request's page both show."""
    asked, by_default = _asked_model(row, body)
    return {
        "request_id": row.request_code,
        "app": None if row.app_id is None else {"name": row.app_name, "deleted": row.app_deleted},
        "status": row.status,
        "reason": row.status_reason,
        # The provider that answered isn't the one the app asked for.
        "backup": row.provider is not None and _provider_of(asked, settings) not in (None, row.provider),
        # Only for a request that named no model: the model of its last try, or else the default. A try that wrote
        # nothing has no model saved, so then it's the default too.
        "default_model": (row.model or asked) if by_default else None,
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
            _summary(row, settings, _row_body(row)) | {"tokens_in": row.tokens_in, "tokens_out": row.tokens_out}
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


def _why_it_went_on(attempt: RequestAttempt, provider: str, next_provider: str | None) -> str:
    """What happened to a failed try, and what was tried after it, if anything."""
    if attempt.failure_kind is None:  # not the provider's failure: the app hung up, or the gateway was stopped
        return attempt.error_message
    why = f"{provider_label(provider)} {WHAT_HAPPENED[attempt.failure_kind]}"
    if next_provider is None:
        return why
    return f"{why}, tried {'it again' if next_provider == provider else provider_label(next_provider)}"


def _step(
    kind: str,
    name: str,
    started_at: datetime,
    ended_at: datetime | None,
    passed: bool | None,
    *,
    provider: str | None = None,
    model: str | None = None,
    why: str | None = None,
) -> dict:
    return {
        "kind": kind,
        "name": name,
        "provider": provider,
        "model": model,
        "started_at": started_at,
        "ms": None if ended_at is None else took_ms(ended_at - started_at),
        "passed": passed,
        "why": why,
    }


def _try_step(attempt: RequestAttempt, provider: str, next_provider: str | None) -> dict:
    ended_at, why = attempt.ended_at, None
    passed = None if ended_at is None else not attempt.is_failed
    if attempt.error_message == CRASH_REASON:
        # It was ended at the gateway's next start, so how long it really took isn't known.
        ended_at, why = None, "the gateway crashed during it"
    elif attempt.is_failed:
        why = _why_it_went_on(attempt, provider, next_provider)
    return _step(
        "try", "try", attempt.created_at, ended_at, passed, provider=provider, model=attempt.model_name, why=why
    )


def _steps(checks: Sequence[RequestCheck], attempts: Sequence[Row], reason: str | None) -> list[dict]:
    """What happened to a request, in order: its checks, and each try right after the reserve for it. Empty for a
    request from before the checks were saved."""
    # Each try by its id, with the provider of the try after it.
    providers = [provider for _, provider in attempts]
    tries = {
        attempt.id: (attempt, provider, next_provider)
        for (attempt, provider), next_provider in zip(attempts, providers[1:] + [None])
    }
    steps = []
    for index, check in enumerate(checks):
        attempt, provider, next_provider = tries.get(check.request_attempt_id, (None, None, None))
        why = None if check.is_passed else reason
        # A reserve that failed with another after it is always a retry that couldn't be paid, so the backup was next.
        unpaid = check.name == "reserve" and not check.is_passed
        if unpaid and any(later.name == "reserve" for later in checks[index + 1 :]):
            provider = steps[-1]["provider"]  # of the settle before it: the try that failed
            why = f"not enough left to try {provider_label(provider)} again"
        ran = check.created_at, check.ended_at, check.is_passed
        steps.append(_step("check", check.name, *ran, provider=provider, why=why))
        if check.name == "reserve" and attempt:
            steps.append(_try_step(attempt, provider, next_provider))
    return steps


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
        of_this = select(RequestCheck).where(RequestCheck.request_id == row.id).order_by(RequestCheck.id)
        checks = (await session.scalars(of_this)).all()
        body = _sent_body(row.prompt) if row.was_read else None
        summary = _summary(row, settings, body)
        backup_reason = None
        if summary["backup"]:
            asked = _provider_of(_asked_model(row, body)[0], settings)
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
        "steps": _steps(checks, attempts, row.status_reason),
    }


# A POST, because each look is saved.
@router.post("/{request_code}/key/show")
async def show_key(request_code: str, admin: Admin, request: Request) -> dict[str, str]:
    if not _could_exist(request_code):
        raise not_found("There is no such request")
    state = request.app.state
    return {"key": await show_request_key(state.session_factory, request_code, admin.id, state.clock.now())}
