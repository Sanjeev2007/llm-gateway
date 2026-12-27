"""Many requests (task 79): fill a test database's request log with made-up requests, to try the search on.

It works on the database the settings name, and only on one with "test" in its name. The tables must be there, so
build them first, then point a settings file at that database:

Run from backend/:  uv run alembic -x db_url=postgresql+asyncpg://localhost/llm_gateway_test_many upgrade head
                    SETTINGS_FILE=/path/test-settings.yaml uv run python -m scripts.many_requests
"""
import argparse
import asyncio
from datetime import datetime, timedelta
import json
import random
import sys

from sqlalchemy import insert, select, text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

from app.core.clock import Clock
from app.core.dashboard_errors import DashboardError
from app.core.db import create_engine_for_url, create_session_factory, read_dict
from app.core.errors import invalid_key, over_budget, provider_failed
from app.core.key_lock import KeySecretError, lock_key, make_key
from app.core.request_ids import make_request_code
from app.core.settings import ModelConfig, Settings, SettingsError, load_settings
from app.models import AiProvider, App, AppDeveloper, Developer, GatewayKey, Request, RequestAttempt
from app.services.ai_providers import fill_providers
from app.services.apps import save_app
from app.services.request_attempts import model_and_prices, nothing_written

COUNT = 100_000
SPREAD = timedelta(days=90)
# Each app with its developer. The first sends the most.
APPS = {
    "Load survey chat": "Maria Lopez",
    "Load invoice reader": "Raj Iyer",
    "Load support desk": "Chen Wang",
    "Load report builder": "Amara Okafor",
    "Load meeting notes": "Lukas Weber",
}
APP_WEIGHTS = (40, 25, 20, 10, 5)
# Of every 1,000 requests. Only a few are still running, and those only just arrived.
OUTCOMES = {"done": 850, "refused": 80, "failed": 69, "started": 1}
BACKUP_SHARE = 0.05  # of the answered ones, how many needed the backup
SENTENCES = (
    "Delivery took longer than the shop promised.",
    "The invoice was sent twice and nobody answered my email.",
    "Support was friendly and solved the problem at once.",
    "The new checkout page is much easier to use.",
    "Please add an export of the monthly report.",
    "The parcel arrived damaged, but the refund was quick.",
    "I could not log in after the last update.",
    "Prices went up and the newsletter did not say why.",
    "The meeting was moved and half of the team did not know.",
    "Great product, I would order it again.",
)


class ManyRequestsError(Exception):
    """The command can't run. Nothing was changed."""


def check_test_database(engine: AsyncEngine) -> None:
    """Raise if the engine's database isn't a test one: made-up requests must not get into real data."""
    database = engine.url.database or ""
    if "test" not in database:
        raise ManyRequestsError(f"'{database}' is not a test database, so nothing was added.")


async def load_apps(session: AsyncSession, now: datetime) -> dict[str, int]:
    """Each load app's key id, in the order of APPS. The apps are made on the first run and used again after."""
    query = select(App.name, GatewayKey.id).join(GatewayKey, GatewayKey.app_id == App.id)
    keys = await read_dict(session, query.where(App.name.in_(APPS), ~GatewayKey.is_cancelled))
    for name, developer_name in APPS.items():
        if name in keys:
            continue
        app = await save_app(session, name, now - SPREAD)
        email = f"{developer_name.lower().replace(' ', '.')}@load.example.com"
        developer = Developer(name=developer_name, email=email, created_at=now - SPREAD)
        key = GatewayKey(**lock_key(make_key()), app_id=app.id, created_at=now - SPREAD)
        session.add_all([developer, key])
        await session.flush()
        session.add(AppDeveloper(app_id=app.id, developer_id=developer.id, created_at=now - SPREAD))
        keys[name] = key.id
    return {name: keys[name] for name in APPS}


def _attempt(rng: random.Random, model: ModelConfig, price_list: str, status: str, started_at: datetime) -> dict:
    """A try at this model that ended as `status` says, "started" for one still running. Without its ids."""
    attempt = model_and_prices(model) | {
        "input_tokens": None,
        "output_tokens": None,
        "real_cost": None,
        "demo_cost": None,
        "failure_kind": None,
        "error_message": None,
        "is_failed": status == "failed",
        "created_at": started_at,
        "ended_at": None if status == "started" else started_at + timedelta(seconds=rng.uniform(0.3, 4)),
    }
    if status == "failed":
        failure = {"failure_kind": "hiccup", "error_message": "the provider answered with an error"}
        attempt |= nothing_written(price_list) | failure
    elif status == "done":
        tokens_in, tokens_out = rng.randint(20, 2000), rng.randint(5, 500)
        real_cost, demo_cost, _ = model.attempt_costs(tokens_in, tokens_out, price_list)
        attempt |= {
            "input_tokens": tokens_in,
            "output_tokens": tokens_out,
            "real_cost": real_cost,
            "demo_cost": demo_cost,
        }
    return attempt


def _made_up_request(
    rng: random.Random, keys: dict[str, int], models: list[ModelConfig], settings: Settings, now: datetime
) -> tuple[dict, list[tuple[str, dict]]]:
    """One request and its tries, each with its provider's name. A refused one has none.

    Its tries hold no reserved money: no budget paid for it."""
    status = rng.choices(list(OUTCOMES), list(OUTCOMES.values()))[0]
    age = timedelta(minutes=1) if status == "started" else SPREAD
    sent_at = now - age * rng.random()
    app_name = rng.choices(list(keys), APP_WEIGHTS)[0]
    model = rng.choices(models, (5, 3, 2)[: len(models)])[0]
    comments = " ".join(rng.choices(SENTENCES, k=rng.randint(1, 12)))
    messages = [
        {"role": "system", "content": "You help the team at Veridian Insights. Answer briefly."},
        {"role": "user", "content": f"Which themes come up in these comments? {comments}"},
    ]
    request = {
        "request_code": None,
        "gateway_key_id": keys[app_name],
        "prompt": json.dumps({"model": model.name, "messages": messages}),
        "reply": None,
        "replied_at": None,
        "status": status,
        "status_reason": None,
        "created_at": sent_at,
    }
    attempts = []
    if status == "refused":
        # Over budget, or a key nobody was given: that request has no app.
        refusal = over_budget(model.provider, [])
        if rng.random() < 0.25:
            refusal, app_name, request["gateway_key_id"] = invalid_key(), None, None
        request["status_reason"] = refusal.reason
    else:
        if status == "done" and rng.random() < BACKUP_SHARE:
            attempts.append((model.provider, _attempt(rng, model, settings.price_list, "failed", sent_at)))
            model = settings.models[model.backup_model]
        attempts.append((model.provider, _attempt(rng, model, settings.price_list, status, sent_at)))
        if status == "failed":
            request["status_reason"] = provider_failed().reason
        elif status == "done":
            request["reply"] = " ".join(rng.choices(SENTENCES, k=rng.randint(1, 4)))
            request["replied_at"] = attempts[-1][1]["ended_at"]
    request["request_code"] = make_request_code(app_name, sent_at)
    return request, attempts


async def add_many_requests(engine: AsyncEngine, settings: Settings, count: int = COUNT) -> None:
    """Add this many requests with their tries, in one transaction: all of them or none."""
    check_test_database(engine)
    now = Clock(settings.test_today).now()
    rng = random.Random(79)  # the same spread every time
    await fill_providers(engine, settings, now)  # the gateway may not have started yet
    # One model of each provider the settings have.
    models = list({model.provider: model for model in settings.models.values()}.values())
    async with create_session_factory(engine)() as session, session.begin():
        keys = await load_apps(session, now)
        provider_ids = await read_dict(session, select(AiProvider.name, AiProvider.id))
        made = [_made_up_request(rng, keys, models, settings, now) for _ in range(count)]
        # All rows in a few statements. An empty value is written too, so that no row needs a statement of its own.
        in_bulk = {"render_nulls": True}
        add_requests = insert(Request).returning(Request.id, sort_by_parameter_order=True)
        request_ids = await session.scalars(add_requests, [request for request, _ in made], execution_options=in_bulk)
        tries = [
            attempt | {"request_id": request_id, "ai_provider_id": provider_ids[provider]}
            for request_id, (_, attempts) in zip(request_ids, made)
            for provider, attempt in attempts
        ]
        await session.execute(insert(RequestAttempt), tries, execution_options=in_bulk)
        # So that PostgreSQL knows right away how big the tables are now, and plans its searches for that.
        await session.execute(text("ANALYZE requests, request_attempts"))


async def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--count", type=int, default=COUNT, help=f"how many requests (default {COUNT:,})")
    args = parser.parse_args()

    try:
        settings = load_settings()
    except SettingsError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    engine = create_engine_for_url(settings.database_url)
    try:
        await add_many_requests(engine, settings, args.count)
    except (ManyRequestsError, DashboardError, KeySecretError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    finally:
        await engine.dispose()

    print(f"Added {args.count:,} requests to '{engine.url.database}'.")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
