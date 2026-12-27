"""Shared by the tests: settings, a running gateway and one way to send a request."""
import asyncio
from contextlib import asynccontextmanager, contextmanager
from dataclasses import replace
from datetime import date, datetime
from decimal import Decimal
import os
from pathlib import Path
import smtplib
import socket
import subprocess
import sys

import httpx
from sqlalchemy import event, make_url, select, text
from sqlalchemy.dialects.postgresql import insert
import yaml

from app.core.db import create_session_factory
from app.core.key_lock import lock_key
from app.core.settings import DEFAULT_SETTINGS_PATH, ModelConfig, ModelPrice, Settings
from app.main import create_app
from app.models import AiProvider, DashboardUser
from app.services.audit import add_audit_record
from app.services.outages import set_provider_down
from app.services.providers.base import Provider, ProviderChunk
from tests.conftest import BACKEND_DIR, TEST_DATABASE_URL

NORTHWIND_PRICE = ModelPrice(input_per_1m=Decimal("0.10"), output_per_1m=Decimal("0.40"))
DEMO_PRICE = ModelPrice(input_per_1m=Decimal(50), output_per_1m=Decimal(200))
PASSWORD = "correct horse"


def make_settings(**changes) -> Settings:
    def model(name, provider, backup):
        return ModelConfig(
            name=name, provider=provider, backup_model=backup, real_price=NORTHWIND_PRICE, demo_price=DEMO_PRICE
        )

    settings = Settings(
        company_name="Veridian Insights",
        port=8000,
        database_url=TEST_DATABASE_URL,
        models={
            "gpt-6-luna": model("gpt-6-luna", "openai", "claude-haiku-5-5"),
            "claude-haiku-5-5": model("claude-haiku-5-5", "anthropic", "gpt-6-luna"),
            "northwind-1": model("northwind-1", "northwind", "gpt-6-luna"),
        },
    )
    return replace(settings, **changes)


def write_settings_file(folder: Path, **changes) -> Path:
    """A copy of the project's settings.yaml with some fields changed."""
    fields = yaml.safe_load(DEFAULT_SETTINGS_PATH.read_text(encoding="utf-8")) | changes
    path = folder / "settings.yaml"
    path.write_text(yaml.safe_dump(fields), encoding="utf-8")
    return path


def local(*moment):
    """A moment on the gateway's own clock."""
    return datetime(*moment).astimezone()


@asynccontextmanager
async def running_gateway(settings: Settings | None = None, providers=None):
    """Start a gateway on the test database and give a client for it. `client.app` is the app."""
    app = create_app(settings or make_settings(), providers=providers)
    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            client.app = app
            yield client


@contextmanager
def started_gateway(folder: Path, **changes):
    """Start a real gateway on the test database, as the README says. Gives its port and its process, for the output.
    `changes` are fields of the settings file that the test relies on."""
    with socket.socket() as free:
        free.bind(("127.0.0.1", 0))
        port = free.getsockname()[1]
    settings = write_settings_file(folder, port=port, database_url=TEST_DATABASE_URL, **changes)
    with subprocess.Popen(
        [sys.executable, "-m", "app.main"],
        cwd=BACKEND_DIR,
        env=os.environ | {"SETTINGS_FILE": str(settings)},
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    ) as gateway:
        try:
            assert any("Uvicorn running on" in line for line in gateway.stdout)
            yield port, gateway
        finally:
            gateway.terminate()


def another_browser(client, address="127.0.0.1") -> httpx.AsyncClient:
    """A second browser on the same gateway, with its own cookies, at this address."""
    transport = httpx.ASGITransport(app=client.app, client=(address, 123))
    return httpx.AsyncClient(transport=transport, base_url="http://test")


@asynccontextmanager
async def viewer_of(admin, engine):
    """Mia's browser on the admin's gateway. She's a viewer."""
    async with another_browser(admin) as viewer:
        await sign_up_viewer(viewer, engine)
        yield viewer


def refusal_of(answer):
    return answer.status_code, answer.json()["error"]["type"], answer.json()["error"]["message"]


async def wait_for_blocked(watcher, requests):
    """Wait until every request still running waits for a lock in the database."""
    waiting = text("SELECT count(*) FROM pg_stat_activity WHERE datname = current_database() AND wait_event_type = 'Lock'")
    async with asyncio.timeout(10):
        while await watcher.scalar(waiting) < sum(not request.done() for request in requests):
            await watcher.rollback()  # the list of waiting connections is fixed per transaction
            await asyncio.sleep(0.01)


async def at_once(engine, hold, *actions):
    """Start these while `hold` keeps a lock, so that they really overlap. Gives their answers in the same order."""
    async with engine.connect() as gate, engine.connect() as watcher:
        await gate.execute(text(hold))
        running = [asyncio.create_task(action) for action in actions]
        await wait_for_blocked(watcher, running)
        await gate.rollback()
        return await asyncio.gather(*running)


def user_id(username):
    """The id of the person with this name, for use inside another query."""
    return select(DashboardUser.id).where(DashboardUser.username == username).scalar_subquery()


async def query_rows(engine, query) -> list[tuple]:
    async with engine.connect() as conn:
        return [tuple(row) for row in await conn.execute(text(query))]


async def run_sql(engine, query, **values):
    """Run one statement and save it. Gives the first value of what it returns, if it returns rows."""
    async with engine.begin() as conn:
        result = await conn.execute(text(query), values)
        return result.scalar() if result.returns_rows else None


async def save_key(engine, app_id, plain_key, *, cancelled=False, secret=None) -> int:
    """Store this key for the app, locked with the secret in the environment or with another one. Gives its id."""
    return await run_sql(
        engine,
        "INSERT INTO gateway_keys (app_id, encrypted_key, key_fingerprint, is_cancelled)"
        " VALUES (:app_id, :encrypted_key, :key_fingerprint, :cancelled) RETURNING id",
        app_id=app_id,
        cancelled=cancelled,
        **lock_key(plain_key, secret),
    )


async def add_record(engine, action, *, when, done_by_id=1, **about):
    """One audit record, saved the way the gateway saves it."""
    async with create_session_factory(engine)() as session, session.begin():
        add_audit_record(session, done_by_id=done_by_id, action=action, when=when, **about)


async def set_person(engine, username, column, value):
    """Change a person's role or status directly in the database."""
    async with engine.begin() as conn:
        await conn.execute(
            text(
                f"UPDATE dashboard_users SET {column} = CAST(:value AS dashboard_user_{column})"
                " WHERE username = :username"
            ),
            {"value": value, "username": username},
        )


async def answer_when_overtaken(engine, change, request):
    """Make this change in the database, but only save it once the request has started and waits for it."""
    async with engine.connect() as admin, engine.connect() as watcher:
        await admin.execute(text(change))
        answer = asyncio.create_task(request)
        await wait_for_blocked(watcher, [answer])
        await admin.commit()
        return await answer


@asynccontextmanager
async def slow_changes(engine, change, seconds):
    """Every such change, like "UPDATE ON budget_months", takes this long, so that steps at the same moment overlap."""
    async with engine.begin() as conn:
        await conn.execute(
            text(
                "CREATE FUNCTION slow_change() RETURNS trigger LANGUAGE plpgsql "
                f"AS 'BEGIN PERFORM pg_sleep({seconds}); RETURN NEW; END'"
            )
        )
        await conn.execute(
            text(f"CREATE TRIGGER slow_change BEFORE {change} FOR EACH ROW EXECUTE FUNCTION slow_change()")
        )
    try:
        yield
    finally:
        async with engine.begin() as conn:
            await conn.execute(text("DROP FUNCTION slow_change CASCADE"))


def audit_saves_slowly(engine):
    """A save of a record takes long enough for a second change to arrive meanwhile."""
    return slow_changes(engine, "INSERT ON audit_records", 0.2)


async def set_one_budget(engine, months, *, monthly=50, alert=None):
    """The app's one budget (id 1), with only these months: each (the day it starts, what was spent of its $50)."""
    await run_sql(
        engine, "UPDATE budgets SET monthly_amount = :m, alert_below_amount = :a WHERE id = 1", m=monthly, a=alert
    )
    await run_sql(engine, "DELETE FROM budget_months WHERE budget_id = 1")
    for starts_on, spent in months:
        await run_sql(
            engine,
            "INSERT INTO budget_months (budget_id, month_starts_on, added_amount, spent_amount) VALUES (1, :d, 50, :s)",
            d=starts_on,
            s=Decimal(spent),
        )


async def add_apps_with_a_budget(engine, names, *, starts_on, spent=45):
    """Apps with one budget each, at OpenAI, with $50 a month and an alert at $10."""
    await run_sql(
        engine,
        "WITH app AS (INSERT INTO apps (name) SELECT unnest(CAST(:names AS text[])) RETURNING id),"
        " budget AS (INSERT INTO budgets (app_id, ai_provider_id, monthly_amount, alert_below_amount)"
        " SELECT app.id, p.id, 50, 10 FROM app, ai_providers p WHERE p.name = 'openai' RETURNING id)"
        " INSERT INTO budget_months (budget_id, month_starts_on, added_amount, spent_amount)"
        " SELECT id, :d, 50, :s FROM budget",
        names=list(names),
        d=starts_on,
        s=spent,
    )


class FakeProvider(Provider):
    """Sends these pieces, then fails if given an error. `called` says if it was asked at all."""

    def __init__(self, *chunks: ProviderChunk, error: Exception | None = None) -> None:
        self.chunks = chunks
        self.error = error
        self.called = False

    async def stream_chat(self, model, messages, max_tokens: int = 500):
        self.called = True
        for chunk in self.chunks:
            yield chunk
        if self.error:
            raise self.error


class TakesTurns(Provider):
    """Answers its first call as the first of these does, its second as the second, and so on. `calls` counts them."""

    def __init__(self, *turns: Provider) -> None:
        self.turns = turns
        self.calls = 0

    async def stream_chat(self, model, messages, max_tokens: int = 500):
        turn = self.turns[self.calls]
        self.calls += 1
        async for chunk in turn.stream_chat(model, messages, max_tokens):
            yield chunk


async def post_chat(client, key, **body):
    """Post any body as this key's app: `json=` or `content=`, as in httpx."""
    headers = {"Authorization": f"Bearer {key}"} if key else {}
    return await client.post("/v1/chat/completions", headers=headers, **body)


async def send(client, key, content="Hi", model="northwind-1", **extra):
    body = {"model": model, "messages": [{"role": "user", "content": content}], **extra}
    return await post_chat(client, key, json=body)


async def sign_up(client, username="Raj", email="raj@example.com", password=PASSWORD):
    return await client.post("/api/sign-up", json={"username": username, "password": password, "email": email})


async def log_in(browser, username, password=PASSWORD):
    return await browser.post("/api/login", json={"username": username, "password": password})


async def sign_up_viewer(browser, engine):
    """Mia signs up on this browser, which logs her in, and is approved. She's a viewer."""
    await sign_up(browser, "Mia", "mia@example.com")
    await set_person(engine, "Mia", "status", "approved")


class StoppedClock:
    """A gateway clock that stands still at `time`, until a test moves it."""

    def __init__(self, time: datetime) -> None:
        self.time = time

    def now(self) -> datetime:
        return self.time

    def today(self) -> date:
        return self.time.date()


async def add_unusable_key(engine, app_id, *, cancelled=False) -> int:
    """A key that's only a row, for counting: it can't be opened or used. Gives its id."""
    query = "INSERT INTO gateway_keys (encrypted_key, app_id, is_cancelled) VALUES ('locked', :a, :c) RETURNING id"
    return await run_sql(engine, query, a=app_id, c=cancelled)


async def queries_of(browser, ask) -> list[str]:
    """The queries that one `ask` of the gateway takes."""
    return [query for query, _ in await queries_with_values_of(browser, ask)]


async def queries_with_values_of(browser, ask) -> list[tuple[str, tuple]]:
    """The queries that one `ask` of the gateway takes, each with the values filled in for its $1, $2, ..."""
    seen = []

    def keep(_conn, _cursor, query, values, *_):
        seen.append((query, values))

    database = browser.app.state.engine.sync_engine
    event.listen(database, "before_cursor_execute", keep)
    try:
        await ask(browser)
    finally:
        event.remove(database, "before_cursor_execute", keep)
    return seen


async def start_database_door(port: int = 0, answers: asyncio.Event | None = None) -> asyncio.Server:
    """A port that leads to the test database. Closed, the database looks stopped. While `answers` isn't set, it
    hangs: its connections stay open, but nothing gets through."""
    database = make_url(TEST_DATABASE_URL)

    async def copy(reader, writer):
        while block := await reader.read(65536):
            if answers:
                await answers.wait()
            writer.write(block)
        writer.close()

    async def connect(reader, writer):
        to_database = await asyncio.open_connection(database.host, database.port)
        await asyncio.gather(copy(reader, to_database[1]), copy(to_database[0], writer))

    return await asyncio.start_server(connect, "127.0.0.1", port)


async def add_named_app(engine, name):
    await run_sql(engine, "INSERT INTO apps (name) VALUES (:n)", n=name)


async def add_request(engine, key_id, sent_at, *, month_id=None):
    """A request. With a budget month it passed the budget check and has a try there, without one it was refused."""
    request_id = await run_sql(
        engine,
        "INSERT INTO requests (request_code, gateway_key_id, status, prompt, created_at)"
        " VALUES (gen_random_uuid()::text, :k, :st, 'Hi', :s) RETURNING id",
        k=key_id,
        st="done" if month_id else "refused",
        s=sent_at,
    )
    if month_id:
        await run_sql(
            engine,
            "INSERT INTO request_attempts (request_id, ai_provider_id, budget_month_id)"
            " SELECT :r, ai_provider_id, m.id FROM budget_months m JOIN budgets b ON b.id = budget_id WHERE m.id = :m",
            r=request_id,
            m=month_id,
        )


async def developer_links(engine) -> list[tuple]:
    """Who is on which app, as (app id, developer id)."""
    return await query_rows(engine, "SELECT app_id, developer_id FROM app_developers ORDER BY 1, 2")


def answers_with(tokens_in: int, tokens_out: int) -> FakeProvider:
    return FakeProvider(ProviderChunk(text="ok"), ProviderChunk(tokens_in=tokens_in, tokens_out=tokens_out))


class _InSmallBlocks(httpx.AsyncByteStream):
    """A body of which a line arrives over several blocks, as on a network. Can be read more than once."""

    def __init__(self, body: bytes) -> None:
        self.body = body

    async def __aiter__(self):
        for start in range(0, len(self.body), 7):
            yield self.body[start : start + 7]


def event_stream(events: list[str]) -> httpx.Response:
    """A real provider's streamed reply, made of these events (each one's lines written out)."""
    return httpx.Response(200, stream=_InSmallBlocks("".join(f"{event}\n\n" for event in events).encode()))


class StandInProvider:
    """Plays the real providers: answers with `reply`, and keeps what it was sent."""

    def __init__(self, monkeypatch, reply: httpx.Response) -> None:
        self.reply = reply
        self.sent: list[httpx.Request] = []
        transport = httpx.MockTransport(self._answer)
        # Where a real call would leave the computer (conftest.py refuses it there).
        monkeypatch.setattr(
            httpx.AsyncHTTPTransport, "handle_async_request", lambda _, request: transport.handle_async_request(request)
        )

    def _answer(self, request: httpx.Request) -> httpx.Response:
        self.sent.append(request)
        # A new one each time: a retry can't read the one that the first try has read.
        return httpx.Response(self.reply.status_code, headers=self.reply.headers, stream=self.reply.stream)


class StandInGmail:
    """Plays Gmail: keeps what it was sent. Give it an `error` and it fails with it at the login."""

    def __init__(self, monkeypatch, error: Exception | None = None) -> None:
        self.error = error
        self.connections: list[tuple] = []
        self.logins: list[tuple[str, str]] = []
        self.sent: list[tuple] = []  # (the addresses it goes to, the message)
        monkeypatch.setenv("GMAIL_ADDRESS", "gateway@example.com")
        monkeypatch.setenv("GMAIL_APP_PASSWORD", "abcd efgh ijkl mnop")
        monkeypatch.setattr(smtplib, "SMTP_SSL", self._connect)

    def _connect(self, host, port, *, timeout, context):
        self.connections.append((host, port, timeout, context))
        return self

    def __enter__(self):
        return self

    def __exit__(self, *exc_info) -> None:
        pass

    def login(self, address: str, password: str) -> None:
        self.logins.append((address, password))
        if self.error:
            raise self.error

    def send_message(self, message, to_addrs: list[str]) -> None:
        self.sent.append((to_addrs, message))


async def save_provider(session, name: str) -> int:
    """Add a provider in the caller's transaction, if it isn't there. Gives its id."""
    await session.execute(insert(AiProvider).values(name=name).on_conflict_do_nothing())
    return await session.scalar(select(AiProvider.id).where(AiProvider.name == name))


async def add_budget(engine, provider: str) -> None:
    """Give the one seeded app a budget at this provider too, with $50 for this month."""
    async with engine.begin() as conn:
        provider_id = await save_provider(conn, provider)
        budget_id = await conn.scalar(
            text(
                "INSERT INTO budgets (app_id, ai_provider_id, monthly_amount)"
                " SELECT id, :provider_id, 50 FROM apps RETURNING id"
            ),
            {"provider_id": provider_id},
        )
        await conn.execute(
            text("INSERT INTO budget_months (budget_id, month_starts_on, added_amount) VALUES (:b, CURRENT_DATE, 50)"),
            {"b": budget_id},
        )


async def spend_all(engine, provider: str) -> None:
    """Leave no money in the budgets at this provider."""
    query = (
        "UPDATE budget_months SET added_amount = 0 WHERE budget_id IN"
        " (SELECT b.id FROM budgets b JOIN ai_providers p ON p.id = ai_provider_id WHERE p.name = :provider)"
    )
    await run_sql(engine, query, provider=provider)


async def mark_down(client, provider: str, down: bool = True) -> None:
    """Use the outage switch as an admin does. Nobody has signed up here, so there's no id to give."""
    state = client.app.state
    await set_provider_down(state.session_factory, provider, down, None, state.clock)


# Every try at a provider, with the provider's name.
ATTEMPTS = "SELECT p.name AS provider, a.* FROM request_attempts a JOIN ai_providers p ON p.id = a.ai_provider_id"

# The audit with the names it points at, to use as a table.
AUDIT = """(
    SELECT r.*, by_whom.username AS done_by, to_whom.username AS done_to, p.name AS provider,
        d.name AS developer, d.email
    FROM audit_records r
    LEFT JOIN dashboard_users by_whom ON by_whom.id = done_by_id
    LEFT JOIN dashboard_users to_whom ON to_whom.id = done_to_id
    LEFT JOIN ai_providers p ON p.id = ai_provider_id
    LEFT JOIN developers d ON d.id = developer_id
) AS audit"""


async def only_attempt(engine):
    async with engine.connect() as conn:
        return (await conn.execute(text(ATTEMPTS))).one()


async def failures(engine) -> list[tuple]:
    """How each failed try failed, and its error text, in the order of the tries."""
    return await query_rows(
        engine, "SELECT failure_kind::text, error_message FROM request_attempts WHERE is_failed ORDER BY id"
    )


async def budget_money(engine, provider: str) -> tuple:
    """(spent, reserved) of the budget at this provider."""
    query = (
        "SELECT spent_amount, reserved_amount FROM budget_months m JOIN budgets b ON b.id = m.budget_id"
        " JOIN ai_providers p ON p.id = b.ai_provider_id WHERE p.name = :c"
    )
    async with engine.connect() as conn:
        return tuple((await conn.execute(text(query), {"c": provider})).one())
