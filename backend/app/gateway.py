"""One request, from arriving to the reply: key check, log, company, log again."""
import logging

from fastapi import FastAPI
from fastapi.responses import JSONResponse

from app.chat_format import ChatRequest, format_reply, parse_chat_request
from app.errors import GatewayError, invalid_key, key_cancelled, provider_failed
from app.key_check import KeyMatch, find_key, key_from_header
from app.parts import fail_part, finish_part, start_part
from app.providers.base import ProviderError, ProviderResult
from app.request_log import finish_request, save_request

log = logging.getLogger(__name__)


async def handle_chat(app: FastAPI, raw_body: bytes, authorization: str | None) -> JSONResponse:
    state = app.state
    sent_at = state.clock.now()
    prompt = raw_body.decode("utf-8", "replace")
    key: KeyMatch | None = None

    try:
        # The key check comes before anything else (US-04c).
        async with state.session_factory() as session:
            key = await find_key(session, key_from_header(authorization))
        if key is None:
            raise invalid_key()
        if key.cancelled:
            raise key_cancelled()
        chat = parse_chat_request(raw_body, state.settings)
    except GatewayError as error:
        async with state.session_factory() as session, session.begin():
            request_id = await save_request(
                session,
                app_name=key.app_name if key else None,
                key_id=key.key_id if key else None,
                status="refused",
                reason=error.reason,
                prompt=prompt,
                sent_at=sent_at,
            )
        return error.to_response(request_id)

    # Saved before the company is called, so a crash still leaves a record (HLD).
    async with state.session_factory() as session, session.begin():
        request_id = await save_request(
            session, app_name=key.app_name, key_id=key.key_id, status="started", prompt=prompt, sent_at=sent_at
        )
        part_id = await start_part(session, request_id, chat.model, started_at=state.clock.now())

    try:
        result = await _ask_company(app, chat)
    except ProviderError as failure:
        log.warning("%s: %s failed: %s", request_id, chat.model.company, failure)
        error = provider_failed()
        async with state.session_factory() as session, session.begin():
            await fail_part(session, part_id, failure, ended_at=state.clock.now())
            await finish_request(session, request_id, status="failed", reason=error.reason)
        return error.to_response(request_id)

    received_at = state.clock.now()
    async with state.session_factory() as session, session.begin():
        await finish_part(session, part_id, chat.model, result, ended_at=received_at)
        await finish_request(session, request_id, status="done", reply=result.reply, received_at=received_at)
    return JSONResponse(format_reply(request_id, sent_at, result))


async def _ask_company(app: FastAPI, chat: ChatRequest) -> ProviderResult:
    provider = app.state.providers.get(chat.model.company)
    if provider is None:
        raise ProviderError(f"{chat.model.company} is not connected yet")
    return await provider.chat(model=chat.model.name, messages=chat.messages)
