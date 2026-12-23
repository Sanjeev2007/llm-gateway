"""Dashboard addresses for the Requests pages."""
from datetime import timedelta
from decimal import Decimal
import json

from fastapi import APIRouter, Request
from sqlalchemy import Row, select, tuple_

from app.chat_format import text_of
from app.dashboard_errors import bad_request, not_found
from app.errors import company_label
from app.key_lock import KeySecretError, unlock_key
from app.models import Key, Part
from app.models import Request as SavedRequest
from app.request_queries import request_rows, was_marked_down
from app.settings import ModelPrice, Settings
from app.text import clean_text, money_text

router = APIRouter(prefix="/requests")

PAGE_SIZE = 50


def _sent_body(prompt: str) -> object:
    """The saved prompt as the gateway read it. None when it isn't JSON."""
    try:
        return json.loads(prompt.removeprefix("\ufeff"))  # the gateway reads past a BOM, so this does too
    except (ValueError, RecursionError):
        return None


def _could_exist(request_id: str) -> bool:
    """No request's ID has a zero byte, and the database can't even look for one."""
    return "\x00" not in request_id


def _asked_company(row: Row, settings: Settings) -> str | None:
    """The company of the model the app asked for. None when that can't be told."""
    asked = row.asked_model
    if row.unread_prompt is not None:
        body = _sent_body(row.unread_prompt)
        asked = body.get("model") if isinstance(body, dict) else None
    model = settings.models.get(asked.strip()) if isinstance(asked, str) else None
    return model.company if model else None


def _summary(row: Row, settings: Settings) -> dict:
    """What the list and a request's page both show."""
    took = row.received_at and row.received_at - row.sent_at
    return {
        "request_id": row.request_id,
        "app": None if row.app_id is None else {"name": row.app_name, "deleted": row.app_deleted},
        "status": row.status,
        "reason": row.reason,
        # The company that answered isn't the one the app asked for.
        "backup": _asked_company(row, settings) not in (None, row.company),
        "real_cost": money_text(row.real_cost),
        "demo_cost": money_text(row.demo_cost),
        "took_ms": None if took is None else round(took / timedelta(milliseconds=1)),
        "sent_at": row.sent_at,
    }


@router.get("")
async def list_requests(request: Request, before: str | None = None) -> dict:
    settings = request.app.state.settings
    # One more than a page, to say if there are more.
    page = request_rows().order_by(SavedRequest.sent_at.desc(), SavedRequest.request_id.desc()).limit(PAGE_SIZE + 1)
    async with request.app.state.session_factory() as session:
        if before is not None:
            last_shown = select(SavedRequest.sent_at).where(SavedRequest.request_id == before)
            sent_at = await session.scalar(last_shown) if _could_exist(before) else None
            if sent_at is None:
                raise bad_request("before: there is no such request")
            # Older than the last row shown, or sent at the same moment with a smaller ID.
            page = page.where(tuple_(SavedRequest.sent_at, SavedRequest.request_id) < (sent_at, before))
        rows = (await session.execute(page)).all()
    return {
        "price_list": settings.price_list,
        "more": len(rows) > PAGE_SIZE,
        "requests": [
            _summary(row, settings) | {"tokens_in": row.tokens_in, "tokens_out": row.tokens_out}
            for row in rows[:PAGE_SIZE]
        ],
    }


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


def _key_start(locked_key: str | None) -> str | None:
    """Like "gw_8f3k…": enough to tell keys apart."""
    if locked_key is None:
        return None
    try:
        return f"{unlock_key(locked_key)[:7]}…"
    except KeySecretError:
        return None


def _split(price: ModelPrice | None, part: Part, cost: Decimal | None) -> tuple[Decimal | None, Decimal | None]:
    """The input's and the output's share of a part's cost. None for both when this price doesn't give that cost."""
    if price is None or cost is None or part.tokens_in is None:
        return None, None
    shares = price.cost(part.tokens_in, 0), price.cost(0, part.tokens_out)
    return shares if sum(shares) == cost else (None, None)


def _amounts(tokens: int | None, real: Decimal | None, demo: Decimal | None) -> dict:
    return {"tokens": tokens, "real": money_text(real), "demo": money_text(demo)}


def _part(part: Part, settings: Settings) -> dict:
    # The real prices are on the part. Demo prices aren't, so they're the settings' of now.
    real_price = None if part.input_price is None else ModelPrice(part.input_price, part.output_price)
    model = settings.models.get(part.model)
    real_in, real_out = _split(real_price, part, part.real_cost)
    demo_in, demo_out = _split(model and model.demo_price, part, part.demo_cost)
    tokens = None if part.tokens_in is None else part.tokens_in + part.tokens_out
    return {
        "company": part.company,
        "model": part.model,
        "failed": part.failed,
        "error": part.error,
        "running": part.ended_at is None,
        "input": _amounts(part.tokens_in, real_in, demo_in),
        "output": _amounts(part.tokens_out, real_out, demo_out),
        "total": _amounts(tokens, part.real_cost, part.demo_cost),
    }


@router.get("/{request_id}")
async def open_request(request_id: str, request: Request) -> dict:
    settings = request.app.state.settings
    one = (
        request_rows()
        .add_columns(SavedRequest.prompt, SavedRequest.reply, Key.key, Key.cancelled)
        .where(SavedRequest.request_id == request_id)
    )
    async with request.app.state.session_factory() as session:
        row = (await session.execute(one)).one_or_none() if _could_exist(request_id) else None
        if row is None:
            raise not_found("There is no such request")
        parts = (await session.scalars(select(Part).where(Part.request_id == request_id).order_by(Part.id))).all()
        summary = _summary(row, settings)
        backup_reason = None
        if summary["backup"]:
            asked = _asked_company(row, settings)
            # As it was when the first try began: the gateway looks at the switch after the request has arrived.
            if await was_marked_down(session, asked, parts[0].started_at):
                backup_reason = f"{company_label(asked)} was marked down"

    messages = _messages(row.prompt)
    return summary | {
        "app": summary["app"] and {"id": row.app_id} | summary["app"],
        "key_start": _key_start(row.key),
        "key_cancelled": bool(row.cancelled),
        "backup_reason": backup_reason,
        "messages": messages,
        "prompt": row.prompt if messages is None else None,
        "reply": row.reply,
        "parts": [_part(part, settings) for part in parts],
    }
