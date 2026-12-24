"""One request, from arriving to the reply: key check, which provider, budget reserve, log, provider, log again."""
from datetime import datetime
from decimal import Decimal
import logging

from fastapi import FastAPI
from fastapi.responses import JSONResponse

from app.core.errors import GatewayError, provider_failed
from app.schemas.chat_format import format_reply, parse_chat_request
from app.services.budgets import reserve_for_request, settle_request
from app.services.key_check import KeyMatch, check_key, find_key, key_from_header
from app.services.outages import choose_model
from app.services.parts import fail_part, finish_part, start_part
from app.services.providers.base import ProviderError
from app.services.request_log import finish_request, save_request

log = logging.getLogger(__name__)


async def _record_refusal(
    app: FastAPI, key: KeyMatch | None, error: GatewayError, prompt: str, sent_at: datetime
) -> JSONResponse:
    async with app.state.session_factory() as session, session.begin():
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


async def handle_chat(app: FastAPI, raw_body: bytes, authorization: str | None) -> JSONResponse:
    state = app.state
    sent_at = state.clock.now()
    prompt = raw_body.decode("utf-8", "replace")
    key: KeyMatch | None = None

    try:
        # The key check comes before anything else (US-04c).
        async with state.session_factory() as session:
            key = await find_key(session, key_from_header(authorization))
        check_key(key)
        chat = parse_chat_request(raw_body, state.settings)
        # From here on only this model counts: its provider is called, and its budget pays.
        model = await choose_model(state.session_factory, chat.model, state.settings, state.clock)
        caller = state.providers[model.provider]

        # Check, reserve and save as started in one transaction so reserved and requests never drift.
        async with state.session_factory() as session, session.begin():
            reservation = await reserve_for_request(
                session,
                app_id=key.app_id,
                model=model,
                messages=chat.messages,
                max_tokens=chat.max_tokens,
                settings=state.settings,
                today=sent_at.date(),
            )
            request_id = await save_request(
                session,
                app_name=key.app_name,
                key_id=key.key_id,
                status="started",
                prompt=prompt,
                sent_at=sent_at,
                reserved_amount=reservation.reserved_amount,
                budget_month_id=reservation.budget_month_id,
            )
            part_id = await start_part(session, request_id, model, started_at=state.clock.now())
    except GatewayError as error:
        return await _record_refusal(app, key, error, prompt, sent_at)

    try:
        result = await caller.chat(model=model.name, messages=chat.messages, max_tokens=chat.max_tokens)
    except ProviderError as failure:
        log.warning("%s: %s failed: %s", request_id, model.provider, failure)
        error = provider_failed()
        async with state.session_factory() as session, session.begin():
            await fail_part(
                session, part_id, failure, ended_at=state.clock.now(), price_list=state.settings.price_list
            )
            await settle_request(
                session,
                budget_month_id=reservation.budget_month_id,
                reserved_amount=reservation.reserved_amount,
                cost=Decimal(0),
            )
            await finish_request(session, request_id, status="failed", reason=error.reason)
        return error.to_response(request_id)

    received_at = state.clock.now()
    async with state.session_factory() as session, session.begin():
        charged_cost = await finish_part(
            session, part_id, model, result, ended_at=received_at, price_list=state.settings.price_list
        )
        await settle_request(
            session,
            budget_month_id=reservation.budget_month_id,
            reserved_amount=reservation.reserved_amount,
            cost=charged_cost,
        )
        await finish_request(session, request_id, status="done", reply=result.reply, received_at=received_at)
    return JSONResponse(format_reply(request_id, sent_at, result))
