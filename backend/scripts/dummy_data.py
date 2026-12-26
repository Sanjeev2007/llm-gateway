"""Dummy data (task 130): 1,000 apps and 1,000 people to try the big lists with, sample usage for the apps, and
their removal.

It works on the database the settings name. Approved dummies log in with DUMMY_PASSWORD from .env. No audit entries.

Run from backend/:  uv run python -m scripts.dummy_data add
                    uv run python -m scripts.dummy_data add-usage
                    uv run python -m scripts.dummy_data remove
"""
import argparse
import asyncio
from bisect import bisect
from collections import defaultdict
from datetime import date, datetime, timedelta
from decimal import Decimal
import json
import os
import random
import re
import sys

import asyncpg
from sqlalchemy import Integer, and_, cast, delete, exists, func, insert, make_url, or_, select, update
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

from app.core.clock import Clock, day_start
from app.core.db import create_engine_for_url, create_session_factory, read_dict
from app.core.errors import bad_request, invalid_key, key_cancelled, provider_failed
from app.core.key_lock import KeySecretError, lock_key, make_key
from app.core.passwords import hash_password
from app.core.request_ids import request_code_start
from app.core.settings import FAKE_PROVIDER, Settings, SettingsError, load_settings
from app.models import (
    IS_APPROVED_ADMIN,
    AiProvider,
    App,
    AppDeveloper,
    AuditRecord,
    Budget,
    BudgetMonth,
    DashboardUser,
    Developer,
    GatewayKey,
    Login,
    Request,
    RequestAttempt,
)
from app.schemas.login import SHORTEST_PASSWORD
from app.services.ai_providers import fill_providers
from app.services.budgets import max_request_cost
from app.services.developers import lock_developers
from app.services.providers.northwind import REFUSALS, NorthwindProvider
from app.services.request_attempts import model_and_prices, nothing_written
from app.services.top_ups import _find_due_budgets, add_months, bring_budget_up_to_date, month_left

PASSWORD_ENV_NAME = "DUMMY_PASSWORD"
APPS, PEOPLE, BUSY_APPS, REQUESTS = 1000, 1000, 100, 10_000
USAGE_REQUESTS = 2_000
# How many requests `add-usage` gives an app: most of them few. Even the most is fewer than each of the 20 busiest
# that `add` made sends, also over 3 days, so those stay on top and keep their own bands on the Live map.
USAGE_SHARES = (1, 1, 1, 2, 2, 2, 3, 3, 4, 6)

# The marks. `remove` finds the dummies by these and the audit. Each is a whole shape, so that something of the
# user's own that merely looks similar is left alone. A real request code ends in 4 characters, a dummy's in 5 or more.
NAME_MARK = r"[a-z]+\.[a-z]+-d[0-9]{4,}"  # of a person or a developer, as _marked_name writes it
DUMMY_USER = and_(
    DashboardUser.username.regexp_match(f"^{NAME_MARK}$"),
    DashboardUser.email == DashboardUser.username + "@example.com",
)
APP_MARK = r" \(dummy [0-9]{4,}\)$"
# A dummy app was never "added" in the audit, unlike every app made in the dashboard: so an app of the user's own is
# left alone, whatever its name. A dummy that was renamed is found by its old name, which the audit has.
DUMMY_APP = and_(
    ~exists().where(AuditRecord.app_id == App.id, AuditRecord.action == "app_added"),
    or_(
        App.name.regexp_match(APP_MARK),
        exists().where(
            AuditRecord.app_id == App.id,
            AuditRecord.action == "app_renamed",
            AuditRecord.old_value.regexp_match(APP_MARK),
        ),
    ),
)
DUMMY_DEVELOPER = Developer.email.regexp_match(rf"^{NAME_MARK}@example\.com$")
DUMMY_REQUEST = Request.request_code.regexp_match(r"_d[0-9]{4,}$")

# A dummy that can be deleted: nothing that has to stay points at it. An audit entry can't be deleted, and a request
# someone really sent is theirs. Deleting the other dummy rows doesn't change the answer.
FREE_USER = and_(
    DUMMY_USER,
    ~exists().where(or_(AuditRecord.done_by_id == DashboardUser.id, AuditRecord.done_to_id == DashboardUser.id)),
)
FREE_APP = and_(
    DUMMY_APP,
    ~exists().where(AuditRecord.app_id == App.id),
    ~exists().where(GatewayKey.app_id == App.id, Request.gateway_key_id == GatewayKey.id, ~DUMMY_REQUEST),
)

FIRST_NAMES = (
    "maria", "raj", "chen", "amara", "lukas", "sofia", "kenji", "fatima", "diego", "nina", "omar", "priya", "jonas",
    "leila", "mateo", "ingrid", "tunde", "elena", "arjun",
)
LAST_NAMES = (
    "lopez", "iyer", "wang", "okafor", "weber", "rossi", "sato", "haddad", "garcia", "novak", "farouk", "nair",
    "larsen", "karimi", "silva", "berg", "adeyemi", "petrova", "mehta", "kim", "dubois",
)
APP_SUBJECTS = (
    "Invoice", "Survey", "Support", "Contract", "Admissions", "Airline", "Ambulance", "Apprentice", "Aquarium",
    "Archive", "Auction", "Bakery", "Ballet", "Barn", "Bicycle", "Boiler", "Booking", "Bridge", "Butcher", "Camera",
    "Campaign", "Campsite", "Canal", "Canteen", "Carpet", "Catalogue", "Catering", "Ceramics", "Charity",
    "Checkout", "Cinema", "Claim", "Classroom", "Cleaning", "Clinic", "Clothing", "Coffee", "Concert", "Conference",
    "Costume", "Council", "Courtroom", "Crane", "Cricket", "Curriculum", "Cycling", "Dairy", "Dance", "Delivery",
    "Dental", "Design", "Dock", "Donation", "Email", "Energy", "Engine", "Enquiry", "Equipment", "Exam",
    "Exhibition", "Expense", "Factory", "Farm", "Ferry", "Festival", "Film", "Fishery", "Fleet", "Florist",
    "Football", "Forestry", "Furniture", "Gallery", "Garage", "Garden", "Grain", "Grant", "Greenhouse", "Grocery",
    "Gym", "Hangar", "Harbour", "Harvest", "Heating", "Herd", "Heritage", "Hiring", "History", "Holiday",
    "Homework", "Hospital", "Hotel", "Housing", "Inspection", "Insurance", "Interview", "Inventory", "Irrigation",
    "Jewellery", "Joinery", "Journal", "Kennel", "Kiosk", "Kitchen", "Laboratory", "Landscaping", "Language",
    "Laundry", "Lease", "Lecture", "Leisure", "Lesson", "Library", "Licence", "Lift", "Lighthouse", "Lighting",
    "Livestock", "Locker", "Loyalty", "Magazine", "Mailroom", "Maintenance", "Map", "Marina", "Market", "Meeting",
    "Membership", "Menu", "Metro", "Mill", "Motorway", "Museum", "Music", "Newsletter", "Newsroom", "Nursery",
    "Nutrition", "Observatory", "Office", "Onboarding", "Opera", "Optician", "Orchard", "Orchestra", "Order",
    "Packaging", "Paint", "Pantry", "Parking", "Patent", "Pavement", "Pavilion", "Payroll", "Pension", "Permit",
    "Pharmacy", "Photography", "Physio", "Pipeline", "Planetarium", "Playground", "Plumbing", "Podcast", "Pool",
    "Pottery", "Poultry", "Printing", "Product", "Property", "Publishing", "Quarry", "Radio", "Railway", "Rainfall",
    "Reception", "Recipe", "Recycling", "Referee", "Refund", "Rehearsal", "Repair", "Reservoir", "Restaurant",
    "Retail", "Return", "Roadworks", "Roofing", "Rota", "Rowing", "Rugby", "Safety", "Sailing", "Salon", "Sawmill",
    "Scaffold", "Scholarship", "School", "Sculpture", "Shipping", "Showroom", "Shuttle", "Signage", "Signal",
    "Stable", "Stadium", "Stage", "Station", "Stationery", "Studio", "Supplier", "Tailoring", "Tariff", "Tax",
    "Taxi", "Tender", "Tennis", "Terminal", "Textile", "Theatre", "Ticket", "Timber", "Tournament", "Tractor",
    "Trail", "Training", "Tram", "Travel", "Tunnel", "Turbine", "Uniform", "Upholstery", "Vehicle", "Venue",
    "Veterinary", "Viaduct", "Vineyard", "Visitor", "Volunteer", "Warehouse", "Warranty", "Water", "Weather",
    "Webinar", "Wedding", "Welding", "Wholesale", "Wildlife", "Workshop", "Zoo",
)
APP_JOBS = (
    "helper", "summaries", "replies", "reader", "notes", "sorter", "drafts", "digest", "search", "checker",
    "finder", "assistant", "planner", "tracker", "insights", "desk", "reminders", "briefings", "guide", "alerts",
    "reports", "updates", "bot", "overview", "monitor", "log", "queries", "answers", "adviser",
)
QUESTIONS = (
    "Summarise the comments about delivery times",
    "Draft a polite reply to a customer whose invoice was sent twice",
    "Which three themes come up most in these interviews?",
    "Turn these meeting notes into a list of actions",
    "Translate this product description into German",
    "Is this ticket about billing, a bug or a feature request?",
    "Write a short subject line for the monthly report",
    "What changed between the two versions of this policy?",
)
# What becomes of each request: of every 20, one fails at the provider and two are refused.
OUTCOMES = ("done",) * 17 + ("failed", "refused", "refused")
PROVIDER_ERRORS = (REFUSALS["error"], REFUSALS["too_many_requests"])
# Of every 20 people: an admin, then viewers, waiting, removed and blocked.
PERSON_KINDS = (
    ("admin", "approved"), ("viewer", "waiting"), ("viewer", "approved"), ("viewer", "removed"),
    ("viewer", "rejected"), ("viewer", "waiting"), ("viewer", "removed"),
) + (("viewer", "approved"),) * 13
# The script reads no changed row back, so the session needn't follow what a statement changes.
NO_SYNC = {"synchronize_session": False}


class DummyError(Exception):
    """The command can't run. Nothing was changed."""


def _person(number: int) -> tuple[str, str]:
    """A first and a last name. The two lists' lengths share no divisor, so pairs repeat late."""
    return FIRST_NAMES[number % len(FIRST_NAMES)], LAST_NAMES[number % len(LAST_NAMES)]


def _marked_name(number: int) -> str:
    """A dummy's username, also the first part of a dummy developer's email."""
    name, surname = _person(number)
    return f"{name}.{surname}-d{number:04}"


def _app_name(index: int, number: int) -> str:
    """A dummy app's name with its mark. Subjects and jobs pair up as first and last names do."""
    return f"{APP_SUBJECTS[index % len(APP_SUBJECTS)]} {APP_JOBS[index % len(APP_JOBS)]} (dummy {number:04})"


async def _insert(session: AsyncSession, model, rows: list[dict]) -> list[int]:
    """Add all the rows in a few statements. Gives their ids, in the rows' order."""
    if not rows:
        return []
    statement = insert(model).returning(model.id, sort_by_parameter_order=True)
    return list(await session.scalars(statement, rows, execution_options={"render_nulls": True}))


def _number_of(marked: str) -> int:
    """The number in a dummy's mark."""
    return int(re.findall(r"[0-9]{4,}", marked)[-1])


async def _next_number(session: AsyncSession) -> int:
    """The first number no dummy has had. Only dummies that couldn't be removed can be there."""
    names = []
    for column, mark in (
        (App.name, App.name.regexp_match(APP_MARK)),
        (AuditRecord.old_value, AuditRecord.old_value.regexp_match(APP_MARK)),  # a renamed one's name stays taken
        (DashboardUser.username, DUMMY_USER),
        (Developer.email, DUMMY_DEVELOPER),
    ):
        names += await session.scalars(select(column).where(mark))
    return 1 + max(map(_number_of, names), default=0)


async def _has_own_admin(session: AsyncSession) -> bool:
    return await session.scalar(select(exists().where(IS_APPROVED_ADMIN, ~DUMMY_USER)))


async def _check_can_add(session: AsyncSession) -> None:
    if not await _has_own_admin(session):
        raise DummyError("This database has no approved admin of your own. Sign up first.")
    if await session.scalar(select(or_(exists().where(FREE_APP), exists().where(FREE_USER)))):
        raise DummyError("The dummy data is there already. Remove it first: python -m scripts.dummy_data remove")


async def _add_people(session: AsyncSession, first: int, count: int, password_hash: str, now: datetime) -> None:
    rows = []
    for index, number in enumerate(range(first, first + count)):
        username = _marked_name(number)
        role, status = PERSON_KINDS[index % len(PERSON_KINDS)]
        # Who is waiting signed up in the last two weeks, everyone else before the oldest app.
        age = timedelta(hours=index % 300 + 1) if status == "waiting" else timedelta(days=90 + index % 60, hours=1)
        rows.append(
            {
                "username": username,
                "email": f"{username}@example.com",
                "password_hash": password_hash,
                "role": role,
                "status": status,
                "created_at": now - age,
            }
        )
    await _insert(session, DashboardUser, rows)


async def _add_apps(session: AsyncSession, first: int, count: int, now: datetime) -> list[dict]:
    """The apps with their developers and keys. Gives each app's id, name, times and keys."""
    apps = []
    for index, number in enumerate(range(first, first + count)):
        # 31 to 85 days old: older than any dummy request, and too young for its budgets to have stopped.
        created_at = now - timedelta(days=31 + index * 7 % 55, minutes=index % 600)
        apps.append({"name": _app_name(index, number), "created_at": created_at})
    for app, app_id in zip(apps, await _insert(session, App, apps)):
        app["id"] = app_id

    # Fewer developers than apps, so that some work on several.
    developers = []
    for index, app in enumerate(apps[: max(1, count * 2 // 5)]):
        name, surname = _person(first + index)
        developers.append(
            {
                "name": f"{name.title()} {surname.title()}",
                "email": f"{_marked_name(first + index)}@example.com",
                "created_at": app["created_at"],
            }
        )
    developer_ids = await _insert(session, Developer, developers)
    await _insert(
        session,
        AppDeveloper,
        [
            {"app_id": app["id"], "developer_id": developer_ids[i % len(developer_ids)], "created_at": app["created_at"]}
            for i, app in enumerate(apps)
        ],
    )

    keys = []
    for index, app in enumerate(apps):
        if index % 10 == 0:  # these had their key replaced on the second day
            keys.append((app, "old_key_id", True, app["created_at"] + timedelta(minutes=5)))
            keys.append((app, "key_id", False, app["created_at"] + timedelta(days=1)))
        else:
            keys.append((app, "key_id", False, app["created_at"] + timedelta(minutes=5)))
    key_ids = await _insert(
        session,
        GatewayKey,
        [
            {**lock_key(make_key()), "app_id": app["id"], "is_cancelled": cancelled, "created_at": created_at}
            for app, _, cancelled, created_at in keys
        ],
    )
    for (app, which, _, _), key_id in zip(keys, key_ids):
        app[which] = key_id
    return apps


def _request_times(rng: random.Random, count: int, now: datetime) -> list[datetime]:
    """Times in the last 30 days, oldest first: more in office hours and on weekdays, and some very busy hours."""
    newest = now - timedelta(minutes=1)
    hours = [newest - timedelta(hours=hour + 1) for hour in range(30 * 24)]
    weights = []
    for start in hours:
        weight = 8 if 9 <= start.hour < 18 else 1
        weight *= 3 if start.weekday() < 5 else 1
        weights.append(weight * (6 if rng.random() < 0.02 else 1))
    chosen = rng.choices(hours, weights, k=count)
    return sorted(start + timedelta(seconds=rng.uniform(0, 3600)) for start in chosen)


async def _describe_request(
    rng: random.Random,
    number: int,
    app: dict,
    sent_at: datetime,
    settings: Settings,
    northwind: NorthwindProvider,
    may_be_made_up: bool,
) -> dict:
    """One request as the gateway would have saved it, and its attempt. A refused one has none."""
    model = next(model for model in settings.models.values() if model.provider == FAKE_PROVIDER)
    outcome = OUTCOMES[number % len(OUTCOMES)]
    messages = [
        {"role": "system", "content": "You help the team at Veridian Insights. Answer briefly."},
        {"role": "user", "content": rng.choice(QUESTIONS)},
    ]
    body = {"model": model.name, "messages": messages}
    key_id, refusal = app["key_id"], None
    if outcome == "refused":
        # Why the gateway would refuse it: the replaced key, a made-up key, or a model it doesn't have.
        if "old_key_id" in app:
            key_id, refusal = app["old_key_id"], key_cancelled()
        elif number % 2 and may_be_made_up:
            key_id, refusal = None, invalid_key()
        else:
            body["model"] = "gpt-4o"
            refusal = bad_request("unknown model 'gpt-4o'")

    # The gateway's form of a request code, but with a 5th character or more at the end: the dummy's mark.
    request = {
        "gateway_key_id": key_id,
        "budget_month_id": None,
        "request_code": request_code_start(app["name"] if key_id else None, sent_at) + f"d{number:04}",
        "prompt": json.dumps(body),
        "reply": None,
        "reserved_amount": None,
        "replied_at": None,
        "status": outcome,
        "status_reason": None,
        "created_at": sent_at,
    }
    if refusal:
        return {"request": request | {"status_reason": refusal.reason}, "attempt": None}

    request["reserved_amount"] = max_request_cost(model, messages, settings.short_reply_limit, settings.price_list)
    ended_at = sent_at + timedelta(seconds=rng.uniform(0.3, 4))
    attempt = model_and_prices(model) | {
        "failure_kind": None,
        "error_message": None,
        "created_at": sent_at + timedelta(milliseconds=8),
        "ended_at": ended_at,
        "is_failed": outcome == "failed",
    }
    if outcome == "failed":
        error, kind = rng.choice(PROVIDER_ERRORS)
        attempt |= nothing_written(settings.price_list) | {"failure_kind": kind, "error_message": error}
        request["status_reason"] = provider_failed().reason
        return {"request": request, "attempt": attempt, "cost": Decimal(0)}

    result = await northwind.chat(model.name, messages, max_tokens=settings.short_reply_limit)
    real_cost, demo_cost, charged = model.attempt_costs(result.tokens_in, result.tokens_out, settings.price_list)
    attempt |= {
        "input_tokens": result.tokens_in,
        "output_tokens": result.tokens_out,
        "real_cost": real_cost,
        "demo_cost": demo_cost,
    }
    request |= {"reply": result.reply, "replied_at": ended_at}
    return {"request": request, "attempt": attempt, "cost": charged}


async def _add_budgets(session: AsyncSession, apps: list[dict], sent: list[dict], today: date) -> None:
    """Each app's budgets with every month up to today, as if the top-ups had run. Puts each sent request on its
    Northwind month, and adds up what each month spent."""
    provider_ids = dict((await session.execute(select(AiProvider.name, AiProvider.id))).all())
    budgets = []
    for index, app in enumerate(apps):
        for name, provider_id in provider_ids.items():
            amount = Decimal((5, 10, 20, 50)[index % 4])
            budgets.append(
                {
                    "app_id": app["id"],
                    "ai_provider_id": provider_id,
                    "monthly_amount": amount,
                    "alert_below_amount": amount / 5 if name == FAKE_PROVIDER else None,
                    "created_at": app["created_at"],
                }
            )
    budget_ids = await _insert(session, Budget, budgets)

    spent: dict[tuple[int, date], Decimal] = {}
    starts_of = {}
    for app in apps:
        first = app["created_at"].date()
        starts = [add_months(first, n) for n in range(4)]
        starts_of[app["id"]] = [start for start in starts if start <= today]
    for entry in sent:
        if entry["attempt"] is None:
            continue
        starts = starts_of[entry["app_id"]]
        entry["month"] = entry["app_id"], starts[bisect(starts, entry["request"]["created_at"].date()) - 1]
        spent[entry["month"]] = spent.get(entry["month"], Decimal(0)) + entry["cost"]

    months, northwind_months = [], []
    for budget, budget_id in zip(budgets, budget_ids):
        carried_over = Decimal(0)
        is_northwind = budget["ai_provider_id"] == provider_ids[FAKE_PROVIDER]
        for start in starts_of[budget["app_id"]]:
            used = spent.get((budget["app_id"], start), Decimal(0)) if is_northwind else Decimal(0)
            northwind_months.append((budget["app_id"], start) if is_northwind else None)
            months.append(
                {
                    "budget_id": budget_id,
                    "month_starts_on": start,
                    "added_amount": budget["monthly_amount"],
                    "carried_over_amount": carried_over,
                    "spent_amount": used,
                    "created_at": day_start(start),
                }
            )
            carried_over += budget["monthly_amount"] - used
    month_ids = dict(zip(northwind_months, await _insert(session, BudgetMonth, months)))
    for entry in sent:
        if entry["attempt"] is not None:
            entry["request"]["budget_month_id"] = month_ids[entry["month"]]


async def _describe_requests(
    rng: random.Random, first: int, senders: list[dict], times: list[datetime], settings: Settings
) -> list[dict]:
    """One request for each sender at its time, numbered from `first`."""
    northwind = NorthwindProvider()
    sent, have_sent = [], set()
    for number, (app, sent_at) in enumerate(zip(senders, times), start=first):
        # A made-up key is no app's, so an app's first request is with its own: otherwise it might still have none.
        described = await _describe_request(rng, number, app, sent_at, settings, northwind, app["id"] in have_sent)
        have_sent.add(app["id"])
        sent.append(described | {"app_id": app["id"]})
    return sent


async def _insert_requests(session: AsyncSession, sent: list[dict]) -> None:
    """Save the described requests and their attempts. Each one that has an attempt has its budget month by now."""
    request_ids = await _insert(session, Request, [entry["request"] for entry in sent])
    northwind_id = await session.scalar(select(AiProvider.id).where(AiProvider.name == FAKE_PROVIDER))
    await _insert(
        session,
        RequestAttempt,
        [
            entry["attempt"] | {"request_id": request_id, "ai_provider_id": northwind_id}
            for entry, request_id in zip(sent, request_ids)
            if entry["attempt"] is not None
        ],
    )


async def _add_requests(
    session: AsyncSession, apps: list[dict], busy: list[dict], count: int, settings: Settings, now: datetime
) -> None:
    """The apps' budgets, and `count` requests of the busy ones."""
    rng = random.Random(130)  # the same spread every time
    # Some apps send far more than others, so that there is a clear top 20.
    senders = rng.choices(busy, [1 / (rank + 5) for rank in range(len(busy))], k=count) if busy else []
    sent = await _describe_requests(rng, 1, senders, _request_times(rng, len(senders), now), settings)
    await _add_budgets(session, apps, sent, now.date())
    await _insert_requests(session, sent)


async def add_dummies(
    engine: AsyncEngine,
    settings: Settings,
    password: str | None,
    *,
    apps: int = APPS,
    people: int = PEOPLE,
    busy_apps: int = BUSY_APPS,
    requests: int = REQUESTS,
) -> None:
    """Add the dummy data in one transaction: all of it or nothing."""
    if not password or len(password) < SHORTEST_PASSWORD:
        raise DummyError(f"Set {PASSWORD_ENV_NAME} in .env first, at least {SHORTEST_PASSWORD} characters long.")
    # One hash for everyone: hashing is slow on purpose, and 1,000 of them would take most of a minute.
    password_hash = await hash_password(password)
    now = Clock(settings.test_today).now()
    # The gateway may not have started yet.
    await fill_providers(engine, settings, now)
    async with create_session_factory(engine)() as session, session.begin():
        await _check_can_add(session)
        first = await _next_number(session)
        await _add_people(session, first, people, password_hash, now)
        added = await _add_apps(session, first, apps, now)
        await _add_requests(session, added, added[:busy_apps], requests, settings, now)


async def _lock_dummy_apps(session: AsyncSession) -> None:
    """Lock the dummy apps, then their budgets, then their months: the order in which the gateway locks, so that
    neither waits for the other for ever."""
    await session.execute(select(App.id).where(DUMMY_APP).order_by(App.id).with_for_update())
    budgets = select(Budget.id).join(App, App.id == Budget.app_id).where(DUMMY_APP)
    await session.execute(budgets.order_by(Budget.id).with_for_update(of=Budget))
    months = select(BudgetMonth.id).where(BudgetMonth.budget_id.in_(budgets)).order_by(BudgetMonth.id)
    await session.execute(months.with_for_update())


async def _unused_apps(session: AsyncSession) -> list[dict]:
    """The free dummy apps with a working key that never sent a request, as _describe_request wants them."""
    has_sent = exists().where(GatewayKey.app_id == App.id, Request.gateway_key_id == GatewayKey.id)
    names = await read_dict(session, select(App.id, App.name).where(FREE_APP, ~has_sent).order_by(App.id))
    apps = {app_id: {"id": app_id, "name": name} for app_id, name in names.items()}
    keys = select(GatewayKey.id, GatewayKey.app_id, GatewayKey.is_cancelled, GatewayKey.created_at)
    for key in await session.execute(keys.where(GatewayKey.app_id.in_(list(apps))).order_by(GatewayKey.id)):
        if key.is_cancelled:
            apps[key.app_id]["old_key_id"] = key.id
        else:
            apps[key.app_id] |= {"key_id": key.id, "key_made": key.created_at.astimezone()}
    return [app for app in apps.values() if "key_id" in app]


def _usage_senders(rng: random.Random, apps: list[dict], requests: int) -> list[dict]:
    """Who sends each of about `requests` requests: every app at least one, and none more than its share."""
    shares = [rng.choice(USAGE_SHARES) for _ in apps]
    scale = min(1, requests / sum(shares))
    senders = [app for app, share in zip(apps, shares) for _ in range(max(1, round(share * scale)))]
    rng.shuffle(senders)
    return senders


def _usage_times(rng: random.Random, senders: list[dict], now: datetime) -> list[datetime]:
    """Like _request_times, with some in the last hour at any time of day, so that the Live map shows something.
    None is before its sender's key was made."""
    recent = max(1, len(senders) // 200)
    last_hour = [now - timedelta(minutes=rng.uniform(1, 59)) for _ in range(recent)]
    times = sorted(_request_times(rng, len(senders) - recent, now) + last_hour)
    return [max(sent_at, app["key_made"] + timedelta(seconds=1)) for app, sent_at in zip(senders, times)]


async def _make_due_months(session: AsyncSession, app_ids: list[int], today: date) -> None:
    """Add the months these apps' budgets are due but don't have yet, as the gateway does."""
    due = await _find_due_budgets(session, today, app_ids)  # usually none, or few
    for budget in await session.scalars(select(Budget).where(Budget.id.in_(due)).order_by(Budget.id)):
        await bring_budget_up_to_date(session, budget, today, app_deleted=False)


async def _charge_months(session: AsyncSession, app_ids: list[int], sent: list[dict]) -> None:
    """Put each request that has an attempt on its app's Northwind month of that day, and charge it there as if it had
    been settled then: that month spent that much more, and every later one carried over that much less."""
    query = (
        select(Budget.app_id, BudgetMonth)
        .join(BudgetMonth, BudgetMonth.budget_id == Budget.id)
        .join(AiProvider, AiProvider.id == Budget.ai_provider_id)
        .where(AiProvider.name == FAKE_PROVIDER, Budget.app_id.in_(app_ids))
        .order_by(BudgetMonth.month_starts_on)
    )
    months = defaultdict(list)  # by app, oldest first
    for app_id, month in await session.execute(query):
        months[app_id].append(month)

    for entry in sent:
        if entry["attempt"] is None:
            continue
        its_months = months[entry["app_id"]]
        day = entry["request"]["created_at"].date()
        index = bisect(its_months, day, key=lambda month: month.month_starts_on) - 1
        entry["request"]["budget_month_id"] = its_months[index].id
        its_months[index].spent_amount += entry["cost"]
        for later in its_months[index + 1 :]:
            later.carried_over_amount -= entry["cost"]

    if any(month_left(month) < month.reserved_amount for its_months in months.values() for month in its_months):
        raise DummyError("A budget month would go over what it had, so nothing was added.")


async def add_usage(engine: AsyncEngine, settings: Settings, *, requests: int = USAGE_REQUESTS) -> tuple[int, int, int]:
    """Give requests to the free dummy apps that have none, in one transaction: all of them or none. Gives how many
    requests were added, for how many apps, and how many such apps stay at zero."""
    now = Clock(settings.test_today).now()
    rng = random.Random(1300)
    async with create_session_factory(engine)() as session, session.begin():
        await _lock_dummy_apps(session)
        unused = await _unused_apps(session)
        # 1 in 10 stay at zero. Their number says which, so that a second run finds nothing to do.
        apps = [app for app in unused if _number_of(app["name"]) % 10]
        zero = len(unused) - len(apps)
        if not apps:
            return 0, 0, zero

        app_ids = [app["id"] for app in apps]
        await _make_due_months(session, app_ids, now.date())
        senders = _usage_senders(rng, apps, requests)
        number = cast(func.substring(Request.request_code, "[0-9]+$"), Integer)
        highest = await session.scalar(select(func.max(number)).where(DUMMY_REQUEST))
        times = _usage_times(rng, senders, now)
        sent = await _describe_requests(rng, (highest or 0) + 1, senders, times, settings)
        await _charge_months(session, app_ids, sent)
        await _insert_requests(session, sent)
    return len(sent), len(apps), zero


async def _lock_for_removal(session: AsyncSession) -> None:
    """Lock what's about to be looked at and deleted, in the order the gateway locks, so that neither waits for
    the other for ever: people by username, then apps, budgets and months, then developers."""
    await session.execute(
        select(DashboardUser.id)
        .where(or_(DUMMY_USER, IS_APPROVED_ADMIN))
        .order_by(DashboardUser.username)
        .with_for_update(key_share=True)  # audit records can still be saved that point at an own admin
    )
    await _lock_dummy_apps(session)
    await lock_developers(session)


async def _take_off_spending(session: AsyncSession) -> None:
    """Take what the dummy requests cost off the months they were on, so that a month that stays has spent what the
    attempts that are left cost. What later months carried over stays as it is."""
    costs = (
        select(
            Request.budget_month_id,
            # What was charged: the demo price where there is one (services/request_attempts.py).
            func.sum(func.coalesce(RequestAttempt.demo_cost, RequestAttempt.real_cost, 0)).label("cost"),
        )
        .join(RequestAttempt, RequestAttempt.request_id == Request.id)
        .where(DUMMY_REQUEST)
        .group_by(Request.budget_month_id)
        .subquery()
    )
    await session.execute(
        update(BudgetMonth)
        .where(BudgetMonth.id == costs.c.budget_month_id)
        .values(spent_amount=BudgetMonth.spent_amount - costs.c.cost),
        execution_options=NO_SYNC,
    )


async def _delete_rows(session: AsyncSession) -> dict[str, int]:
    """Delete every dummy row that nothing needs. Gives how many went from each table."""
    free_apps = select(App.id).where(FREE_APP)
    budgets = select(Budget.id).where(Budget.app_id.in_(free_apps))
    # What points at something comes before it.
    steps = [
        (Login, Login.dashboard_user_id.in_(select(DashboardUser.id).where(DUMMY_USER))),
        (RequestAttempt, RequestAttempt.request_id.in_(select(Request.id).where(DUMMY_REQUEST))),
        (Request, DUMMY_REQUEST),
        (BudgetMonth, BudgetMonth.budget_id.in_(budgets)),
        (Budget, Budget.app_id.in_(free_apps)),
        (GatewayKey, GatewayKey.app_id.in_(free_apps)),
        # Also of an app that stays: deleting an app takes its developers off.
        (AppDeveloper, AppDeveloper.app_id.in_(select(App.id).where(DUMMY_APP))),
        (App, FREE_APP),
        (
            Developer,
            and_(
                DUMMY_DEVELOPER,
                ~exists().where(AuditRecord.developer_id == Developer.id),
                ~exists().where(AppDeveloper.developer_id == Developer.id),
            ),
        ),
        (DashboardUser, FREE_USER),
    ]
    removed = {}
    for table, rows in steps:
        result = await session.execute(delete(table).where(rows), execution_options=NO_SYNC)
        removed[table.__tablename__] = result.rowcount
    return removed


async def _retire_the_rest(session: AsyncSession) -> None:
    """Leave the dummies that couldn't be deleted as the dashboard would: apps deleted with their key cancelled,
    people removed. No audit records."""
    await session.execute(
        update(GatewayKey)
        .where(GatewayKey.app_id.in_(select(App.id).where(DUMMY_APP)), ~GatewayKey.is_cancelled)
        .values(is_cancelled=True),
        execution_options=NO_SYNC,
    )
    await session.execute(
        update(App).where(DUMMY_APP, ~App.is_deleted).values(is_deleted=True), execution_options=NO_SYNC
    )
    # Removed, and a viewer, as the dashboard removes people. Nobody can log in as them.
    await session.execute(
        update(DashboardUser).where(DUMMY_USER).values(status="removed", role="viewer"), execution_options=NO_SYNC
    )


async def _describe_the_rest(session: AsyncSession) -> list[str]:
    """One line for each dummy that's left: what it stays as, and why."""
    apps = await session.execute(
        select(App.name, exists().where(AuditRecord.app_id == App.id)).where(DUMMY_APP).order_by(App.name)
    )
    developers = await session.execute(
        select(Developer.email, exists().where(AuditRecord.developer_id == Developer.id))
        .where(DUMMY_DEVELOPER)
        .order_by(Developer.email)
    )
    people = await session.scalars(select(DashboardUser.username).where(DUMMY_USER).order_by(DashboardUser.username))
    lines = []
    for name, in_audit in apps:
        why = "the audit has an entry about it" if in_audit else "a request you really sent used its key"
        lines.append(f"app {name}: stays as a deleted app, because {why}.")
    for email, in_audit in developers:
        why = "the audit has an entry about them" if in_audit else "an app of yours has them"
        lines.append(f"developer {email}: stays as a developer, because {why}.")
    lines += [f"person {name}: stays as a removed person, because the audit names them." for name in people]
    return lines


async def remove_dummies(engine: AsyncEngine) -> tuple[dict[str, int], list[str]]:
    """Delete the dummies in one transaction. Gives how many rows went from each table, and a line for each dummy
    that had to stay."""
    async with create_session_factory(engine)() as session, session.begin():
        await _lock_for_removal(session)
        if not await _has_own_admin(session):
            raise DummyError(
                "No approved admin of your own would be left, so nothing was removed. Log in as a dummy admin, "
                "make a person of your own an admin again, then run remove."
            )
        await _take_off_spending(session)
        removed = await _delete_rows(session)
        await _retire_the_rest(session)
        stayed = await _describe_the_rest(session)
    return removed, stayed


async def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=("add", "add-usage", "remove"))
    args = parser.parse_args()

    try:
        settings = load_settings()
    except SettingsError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    print(f"Database: {make_url(settings.database_url).render_as_string(hide_password=True)}", flush=True)

    engine = create_engine_for_url(settings.database_url)
    try:
        if args.command == "add":
            await add_dummies(engine, settings, os.environ.get(PASSWORD_ENV_NAME))
            print(f"Added {APPS} apps and {PEOPLE} people, with about {REQUESTS} requests.")
        elif args.command == "add-usage":
            added, apps, zero = await add_usage(engine, settings)
            done = f"Added {added} requests for {apps} apps." if apps else "Nothing to do, nothing was changed."
            print(f"{done} Dummy apps that stay at zero: {zero}.")
        else:
            removed, stayed = await remove_dummies(engine)
            print("Removed rows: " + ", ".join(f"{table} {count}" for table, count in removed.items()))
            if stayed:
                print("These stay, without their dummy requests:")
                print("\n".join(f"  {line}" for line in stayed))
    except (DummyError, KeySecretError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    except (OSError, SQLAlchemyError, asyncpg.PostgresError, asyncpg.InterfaceError) as exc:
        # The database is down, the connection was lost, or it refused (a name that's taken, say).
        reason = str(getattr(exc, "orig", exc)).partition("\n")[0]
        print(f"Error: nothing was changed. {reason}", file=sys.stderr)
        return 1
    finally:
        await engine.dispose()
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
