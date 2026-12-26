"""One request, from arriving to the reply: key check, which provider, budget reserve, log, provider, log again."""
from datetime import datetime
from decimal import Decimal
import logging

from fastapi import FastAPI
from fastapi.responses import JSONResponse

from app.core.errors import GatewayError, provider_failed
from app.models import App
from app.schemas.chat_format import format_reply, parse_chat_request
from app.services.budgets import reserve_for_request, settle_request
from app.services.key_check import KeyMatch, check_key, key_from_header
from app.services.limits import check_limits
from app.services.outages import choose_model
from app.services.providers.base import ProviderError
from app.services.request_attempts import fail_attempt, finish_attempt, start_attempt
from app.services.request_log import finish_request, save_request

log = logging.getLogger(__name__)


async def _record_refusal(
    app: FastAPI, key: KeyMatch | None, error: GatewayError, prompt: str, sent_at: datetime
) -> JSONResponse:
    async with app.state.session_factory() as session, session.begin():
        request = await save_request(
            session,
            app_name=key.app_name if key else None,
            gateway_key_id=key.key_id if key else None,
            status="refused",
            reason=error.reason,
            prompt=prompt,
            sent_at=sent_at,
        )
    return error.to_response(request.request_code)


async def handle_chat(app: FastAPI, raw_body: bytes, authorization: str | None, address: str) -> JSONResponse:
    """`address` is where the connection comes from, not what the request says about that."""
    state = app.state
    sent_at = state.clock.now()
    prompt = raw_body.decode("utf-8", "replace")

    # The key check comes before anything else (US-04c).
    try:
        key = await state.key_lookup.find(key_from_header(authorization), address)
    except GatewayError as error:
        # A flood of made-up keys. Not saved: that would be the work for the database this is meant to prevent.
        return error.to_response()

    try:
        check_key(key)
        chat = parse_chat_request(raw_body, state.settings)
        # From here on only this model counts: its provider is called, and its budget pays.
        model = await choose_model(state.session_factory, chat.model, state.settings, state.clock)
        caller = state.providers[model.provider]

        # Check, reserve and save as started in one transaction so reserved and requests never drift.
        async with state.session_factory() as session, session.begin():
            # One request of an app at a time from here. Whoever locks both takes the app first, then its budgets.
            # With "key_share", rows that point at the app, such as audit records, can still be saved meanwhile.
            await session.get(App, key.app_id, with_for_update={"key_share": True})
            await check_limits(session, key.app_id, state.clock.now())
            reservation = await reserve_for_request(
                session,
                app_id=key.app_id,
                model=model,
                messages=chat.messages,
                max_tokens=chat.max_tokens,
                settings=state.settings,
                today=sent_at.date(),
            )
            request = await save_request(
                session,
                app_name=key.app_name,
                gateway_key_id=key.key_id,
                status="started",
                prompt=prompt,
                sent_at=sent_at,
                reserved_amount=reservation.reserved_amount,
                budget_month_id=reservation.budget_month_id,
            )
            attempt_id = await start_attempt(session, request.id, model, started_at=state.clock.now())
    except GatewayError as error:
        return await _record_refusal(app, key, error, prompt, sent_at)

    try:
        result = await caller.chat(model=model.name, messages=chat.messages, max_tokens=chat.max_tokens)
    except ProviderError as failure:
        log.warning("%s: %s failed: %s", request.request_code, model.provider, failure)
        error = provider_failed()
        async with state.session_factory() as session, session.begin():
            await fail_attempt(
                session, attempt_id, failure, ended_at=state.clock.now(), price_list=state.settings.price_list
            )
            await settle_request(
                session,
                budget_month_id=reservation.budget_month_id,
                reserved_amount=reservation.reserved_amount,
                cost=Decimal(0),
            )
            await finish_request(session, request.id, status="failed", reason=error.reason)
        return error.to_response(request.request_code)

    replied_at = state.clock.now()
    async with state.session_factory() as session, session.begin():
        charged_cost = await finish_attempt(
            session, attempt_id, model, result, ended_at=replied_at, price_list=state.settings.price_list
        )
        await settle_request(
            session,
            budget_month_id=reservation.budget_month_id,
            reserved_amount=reservation.reserved_amount,
            cost=charged_cost,
        )
        await finish_request(session, request.id, status="done", reply=result.reply, replied_at=replied_at)
    return JSONResponse(format_reply(request.request_code, sent_at, result))
