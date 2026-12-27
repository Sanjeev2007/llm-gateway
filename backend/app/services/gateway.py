"""One request, from arriving to the reply: key check, limits, then its tries. Each try reserves its own money, is
saved, calls a provider and is settled."""
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import date, datetime
import logging

from fastapi import FastAPI
from fastapi.responses import JSONResponse, Response
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.datastructures import State

from app.core.db import is_database_down
from app.core.errors import GatewayError, bad_request, cut_off, database_down, provider_failed
from app.core.settings import ModelConfig
from app.models import App
from app.schemas.chat_format import ChatRequest, StreamFormat, backup_header, format_reply, parse_chat_request
from app.services.budgets import (
    Reservation,
    lock_budgets,
    reserve_for_request,
    settle_request,
    tokens_of_a_failed_try,
)
from app.services.key_check import KeyMatch, check_key, key_from_header
from app.services.limits import check_limits
from app.services.next_try import next_models
from app.services.outages import choose_model
from app.services.providers.base import Listener, ProviderError, ProviderResult
from app.services.request_attempts import fail_attempt, finish_attempt, start_attempt
from app.services.request_log import Checks, finish_request, save_request
from app.services.streaming import StreamedReply

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class RunningRequest:
    """A request that was let through."""

    id: int
    code: str
    app_id: int
    chat: ChatRequest
    checks: Checks  # noted as it goes, and saved with each step
    listener: Listener | None  # the app, if it gets the reply word by word

    def is_beyond_another_try(self) -> bool:
        """The app already has words of this one, or is gone."""
        return self.listener is not None and (self.listener.has_words or self.listener.gone is not None)


@dataclass(frozen=True)
class Try:
    """One try at a provider: the model that's called, its row in the log and the money it holds."""

    model: ModelConfig
    attempt_id: int
    reservation: Reservation


@contextmanager
def _database_needed() -> Iterator[None]:
    """For steps that can't be done without the database. If it can't be reached, the app is told that."""
    try:
        yield
    except Exception as error:
        if not is_database_down(error):
            raise
        log.error("The database can't be reached: %s", type(error).__name__)
        raise database_down() from error


async def _record_refusal(
    state: State, key: KeyMatch | None, error: GatewayError, prompt: str, sent_at: datetime, checks: Checks
) -> JSONResponse:
    async with state.session_factory() as session, session.begin():
        request = await save_request(
            session,
            app_name=key.app_name if key else None,
            gateway_key_id=key.key_id if key else None,
            status="refused",
            reason=error.reason,
            prompt=prompt,
            sent_at=sent_at,
        )
        await checks.save(session, request.id)
    return error.to_response(request.request_code)


async def _start_try(
    session: AsyncSession,
    state: State,
    request: RunningRequest,
    model: ModelConfig,
    today: date,
    failed: frozenset[str] = frozenset(),
) -> Try:
    """Reserve the money of a try and save it as started, in the caller's transaction. `failed` are the providers
    tried before it."""
    with request.checks.noting("reserve") as check:
        reservation = await reserve_for_request(
            session,
            app_id=request.app_id,
            model=model,
            messages=request.chat.messages,
            max_tokens=request.chat.max_tokens,
            settings=state.settings,
            today=today,
            failed=failed,
        )
    attempt_id = await start_attempt(session, request.id, model, reservation, started_at=state.clock.now())
    check["request_attempt_id"] = attempt_id
    return Try(model, attempt_id, reservation)


def _final_error(request: RunningRequest, failed: Try, failure: ProviderError) -> GatewayError:
    """What the app is told when no try is left. `failed` is the last one."""
    if request.listener and request.listener.gone:
        return cut_off(request.listener.gone)
    # Only the provider's own words say what to change. If it's the backup that can't read a request, the asked
    # provider has failed or is marked down, and may answer the same request later.
    if failure.kind == "written_wrong" and failed.model == request.chat.model:
        return bad_request(failure.words)
    return provider_failed()


async def _next_try(state: State, request: RunningRequest, tries: list[Try], failure: ProviderError) -> Try:
    """End the try that just failed, and start the one after it in the same transaction. Otherwise another request
    could take a retry's money in between. A retry that the budget can't pay goes to the backup instead: the half reply
    before it may have cost too much. If none can come after it, the request is saved as failed, and the app's error
    raised."""
    failed, failed_at = tries[-1], state.clock.now()
    tried = [one.model for one in tries]
    models = []
    if not request.is_beyond_another_try():
        models = await next_models(
            state.session_factory, request.chat.model, tried, failure.kind, state.settings, state.clock
        )
        if request.is_beyond_another_try():  # it hung up while a retry waited for its moment
            models = []
    async with state.session_factory() as session, session.begin():
        with request.checks.noting("settle", attempt_id=failed.attempt_id):
            await lock_budgets(session, request.app_id, {model.provider for model in (failed.model, *models)})
            cost = await fail_attempt(
                session,
                failed.attempt_id,
                failed.model,
                request.chat,
                failure,
                ended_at=failed_at,
                price_list=state.settings.price_list,
            )
            await settle_request(session, failed.reservation, cost)
        outcome = _final_error(request, failed, failure)
        providers = frozenset(model.provider for model in tried)
        for model in models:
            try:
                # The limits aren't checked again: they count requests, and this one was let through.
                outcome = await _start_try(session, state, request, model, today=state.clock.today(), failed=providers)
                break
            except GatewayError as no_money:
                outcome = no_money
        if isinstance(outcome, GatewayError):
            # What the app got of its reply before it broke off.
            half_reply = failure.words_received if request.listener else ""
            await finish_request(
                session, request.id, status="failed", reason=outcome.reason, reply=half_reply or None
            )
        await request.checks.save(session, request.id)
    if isinstance(outcome, GatewayError):
        raise outcome
    return outcome


async def _get_reply(state: State, request: RunningRequest, first: Try) -> tuple[Try, ProviderResult]:
    """Try until a provider answers. Gives the try that was answered, still to be settled. Raises the app's error
    when no try is left."""
    tries = [first]
    while True:
        model = tries[-1].model
        try:
            result = await state.providers[model.provider].chat(
                model=model.name,
                messages=request.chat.messages,
                max_tokens=request.chat.max_tokens,
                timeouts=state.settings.reply_timeouts,
                listener=request.listener,
            )
            return tries[-1], result
        except ProviderError as failure:
            # With its tokens: if the database is gone now, this is the only place that says what the try cost.
            tokens = tokens_of_a_failed_try(request.chat.messages, request.chat.max_tokens, failure)
            how = f"failed ({failure.kind}, " if failure.kind else "was cut off ("
            how += f"{tokens[0]} tokens in and {tokens[1]} out)"
            log.warning("%s: %s %s: %s", request.code, model.provider, how, failure)
            tries.append(await _next_try(state, request, tries, failure))


async def _let_through(
    state: State, key: KeyMatch | None, raw_body: bytes, prompt: str, sent_at: datetime, checks: Checks
) -> tuple[RunningRequest, Try]:
    """Check the request, then reserve the money of its first try and save both as started. Raises a refusal."""
    with checks.noting("key", since_arrival=True):  # the lookup of the key was its first part
        check_key(key)
    chat = parse_chat_request(raw_body, state.settings, key.default_model)
    # From here on only this model counts: its provider is called, and its budget pays.
    model = await choose_model(state.session_factory, chat.model, state.settings, state.clock)

    # Check, reserve and save as started in one transaction so reserved and requests never drift.
    async with state.session_factory() as session, session.begin():
        # One request of an app at a time from here. Whoever locks both takes the app first, then its budgets.
        # With "key_share", rows that point at the app, such as audit records, can still be saved meanwhile.
        with checks.noting("limits"):
            app = await session.get_one(App, key.app_id, with_for_update={"key_share": True})
            await check_limits(session, app, state.clock.now(), state.settings.reply_timeouts)
        saved = await save_request(
            session,
            app_name=key.app_name,
            gateway_key_id=key.key_id,
            status="started",
            prompt=prompt,
            sent_at=sent_at,
        )
        listener = Listener() if chat.stream else None
        request = RunningRequest(saved.id, saved.request_code, key.app_id, chat, checks, listener)
        first = await _start_try(session, state, request, model, today=sent_at.date())
        await checks.save(session, request.id)
    return request, first


async def _save_reply(state: State, request: RunningRequest, answered: Try, result: ProviderResult) -> None:
    """Settle the try that was answered and save the request as done."""
    replied_at = state.clock.now()
    async with state.session_factory() as session, session.begin():
        with request.checks.noting("settle", attempt_id=answered.attempt_id):
            charged_cost = await finish_attempt(
                session,
                answered.attempt_id,
                answered.model,
                result,
                ended_at=replied_at,
                price_list=state.settings.price_list,
            )
            await settle_request(session, answered.reservation, charged_cost)
        await finish_request(session, request.id, status="done", reply=result.reply, replied_at=replied_at)
        await request.checks.save(session, request.id)


async def _reply_to(state: State, request: RunningRequest, first: Try) -> ProviderResult:
    """Get the reply and save it. Raises the app's error if there's none."""
    with _database_needed():
        answered, result = await _get_reply(state, request, first)
    try:
        with _database_needed():
            await _save_reply(state, request, answered, result)
    except GatewayError:
        # The app gets its reply all the same. The request stays "started" and its money reserved, until the next start
        # of the gateway ends it, as after a crash. So what it really cost is only in the log.
        tokens = result.tokens_in, result.tokens_out
        log.error("%s: answered by %s with %s tokens in and %s out, but not saved", request.code, result.model, *tokens)
    return result


async def _answer(state: State, raw_body: bytes, authorization: str | None, address: str) -> Response:
    sent_at = state.clock.now()
    checks = Checks(sent_at)
    prompt = raw_body.decode("utf-8", "replace")

    # The key check comes before anything else (US-04c).
    try:
        key = await state.key_lookup.find(key_from_header(authorization), address)
    except GatewayError as error:
        # A flood of made-up keys. Not saved: that would be the work for the database this is meant to prevent.
        return error.to_response()

    try:
        request, first = await _let_through(state, key, raw_body, prompt, sent_at, checks)
    except GatewayError as refusal:
        return await _record_refusal(state, key, refusal, prompt, sent_at, checks)

    replying = _reply_to(state, request, first)
    if request.listener:
        stream_format = StreamFormat(request.code, sent_at, request.chat.model, request.chat.include_usage)
        return StreamedReply(replying, request.listener, stream_format, state.running_streams)
    try:
        result = await replying
    except GatewayError as error:
        return error.to_response(request.code)
    return JSONResponse(
        format_reply(request.code, sent_at, result), headers=backup_header(request.chat.model, result.model)
    )


async def handle_chat(app: FastAPI, raw_body: bytes, authorization: str | None, address: str) -> Response:
    """Answer an app's request. `address` is where the connection comes from, not what the request says about that."""
    try:
        with _database_needed():
            return await _answer(app.state, raw_body, authorization, address)
    except GatewayError as error:
        return error.to_response()  # nothing was saved, so there's no request ID


async def tell_default_model(app: FastAPI, authorization: str | None, address: str) -> Response:
    """Which model the app's requests get that name none. Its key is checked as for a chat, but nothing is saved: it
    isn't a request to an AI."""
    try:
        with _database_needed():
            key = await app.state.key_lookup.find(key_from_header(authorization), address)
        check_key(key)
    except GatewayError as error:
        return error.to_response()
    return JSONResponse({"model": key.default_model})
