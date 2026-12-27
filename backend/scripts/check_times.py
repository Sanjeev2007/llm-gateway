"""Check times (task 97): how long the gateway's own checks take, from the times it saves with each request.

It sends 20 requests one after the other, 20 at once and 20 streamed ones, three times each, from the five apps of
scripts/many_requests.py in turn. First with the request log as it is, then with that script's 100,000 requests in it.
It runs a gateway of its own that has only Northwind AI, the made-up provider. That takes about half a minute.

Like many_requests, it works only on a database with "test" in its name. Build a new one, to start with an empty log,
and copy settings.yaml with that database's address in it.

Run from backend/:  createdb llm_gateway_test_speed
                    uv run alembic -x db_url=postgresql+asyncpg://localhost/llm_gateway_test_speed upgrade head
                    SETTINGS_FILE=/path/test-settings.yaml uv run python -m scripts.check_times
"""
import asyncio
from collections import defaultdict
from datetime import timedelta
from decimal import Decimal
import os
from statistics import median
import sys

from fastapi import FastAPI
import httpx
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dashboard_errors import DashboardError
from app.core.db import create_engine_for_url
from app.core.key_lock import KeySecretError, unlock_key
from app.core.settings import FAKE_PROVIDER, SettingsError, load_settings
from app.main import create_app
from app.models import App, Budget, GatewayKey, Request, RequestCheck
from app.models.requests import CHECK_NAMES
from app.services.app_budgets import add_budgets
from app.services.providers.northwind import NorthwindProvider
from scripts.many_requests import COUNT, ManyRequestsError, add_many_requests, check_test_database, load_apps

REQUESTS = 20
ROUNDS = 3
GOAL_MS = 100
MODEL = "northwind-1"
CHAT = "/v1/chat/completions"
COLUMNS = "{:>10}  {:<13}" + "{:>9}" * len(CHECK_NAMES) + "{:>11}{:>9}{:>14}{:>7}"


async def _ready_apps(session: AsyncSession, app: FastAPI) -> list[str]:
    """Give each load app a budget, and limits that neither the made-up requests nor a second run reach. Gives their
    keys."""
    now = app.state.clock.now()
    key_ids = await load_apps(session, now)
    keys = (await session.scalars(select(GatewayKey).where(GatewayKey.id.in_(key_ids.values())))).all()
    app_ids = [key.app_id for key in keys]
    room = {"max_requests_per_minute": 10_000, "max_tokens_per_minute": 10_000_000, "max_running_requests": 1000}
    await session.execute(update(App).where(App.id.in_(app_ids)).values(room))
    with_budget = (await session.scalars(select(Budget.app_id).where(Budget.app_id.in_(app_ids)))).all()
    for app_id in set(app_ids).difference(with_budget):
        await add_budgets(session, app_id, {FAKE_PROVIDER: (Decimal(1000), None)}, now)
    return [unlock_key(key.encrypted_key) for key in keys]


async def _check_times(session: AsyncSession, after_id: int) -> list[dict[str, float]]:
    """Of each request after this one: how many ms each of its checks took."""
    checks = await session.execute(
        select(RequestCheck.request_id, RequestCheck.name, RequestCheck.ended_at - RequestCheck.created_at).where(
            RequestCheck.request_id > after_id
        )
    )
    by_request = defaultdict(dict)
    for request_id, name, took in checks:
        by_request[request_id][name] = took / timedelta(milliseconds=1)
    return list(by_request.values())


async def _measure(
    app: FastAPI, client: httpx.AsyncClient, keys: list[str], how: str, at_once: int, stream: bool
) -> str:
    """Send the requests, this many at once, each app in turn. Gives the line to print."""
    async with app.state.session_factory() as session:
        in_log = await session.scalar(select(func.count()).select_from(Request))
        last_id = await session.scalar(select(func.coalesce(func.max(Request.id), 0)))
    messages = [{"role": "user", "content": "Summarise this week's comments."}]
    body = {"model": MODEL, "messages": messages, "stream": stream}
    senders = [{"Authorization": f"Bearer {keys[number % len(keys)]}"} for number in range(REQUESTS)]
    for start in range(0, REQUESTS, at_once):
        now = senders[start : start + at_once]
        for answer in await asyncio.gather(*(client.post(CHAT, json=body, headers=sender) for sender in now)):
            answer.raise_for_status()
    load, *_ = os.getloadavg()
    async with app.state.session_factory() as session:
        requests = await _check_times(session, last_id)
    each_check = [f"{median(request[name] for request in requests):.1f}" for name in CHECK_NAMES]
    totals = [sum(request.values()) for request in requests]
    good = f"{sum(total < GOAL_MS for total in totals)} of {len(totals)}"
    return COLUMNS.format(
        f"{in_log:,}", how, *each_check, f"{median(totals):.1f}", f"{max(totals):.1f}", good, f"{load:.0f}"
    )


async def _measure_all(app: FastAPI, client: httpx.AsyncClient, keys: list[str]) -> None:
    for how, at_once, stream in (("one by one", 1, False), ("all at once", REQUESTS, False), ("streamed", 1, True)):
        for _ in range(ROUNDS):
            print(await _measure(app, client, keys, how, at_once, stream), flush=True)


async def check_times(app: FastAPI, count: int = COUNT) -> None:
    """Measure with the log as it is, then with `count` more requests in it."""
    check_test_database(app.state.engine)
    async with app.router.lifespan_context(app):
        async with app.state.session_factory() as session, session.begin():
            keys = await _ready_apps(session, app)
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://gateway") as client:
            print(f"\nMilliseconds, the median of {REQUESTS} requests. Load: how busy this computer is.")
            print(COLUMNS.format("in the log", "sent", *CHECK_NAMES, "all four", "slowest", f"under {GOAL_MS} ms", "load"))
            await _measure_all(app, client, keys)
            # Not with the gateway's own engine: that gives up on a statement as long as this one.
            filler = create_engine_for_url(app.state.settings.database_url)
            await add_many_requests(filler, app.state.settings, count)
            await filler.dispose()
            await _measure_all(app, client, keys)


async def main() -> int:
    try:
        # Only the made-up provider, so that nothing here can cost real money.
        await check_times(create_app(load_settings(), providers={FAKE_PROVIDER: NorthwindProvider()}))
    except (SettingsError, ManyRequestsError, DashboardError, KeySecretError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
