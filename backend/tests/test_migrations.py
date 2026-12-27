"""Tasks 118 to 123: each migration to the new table format, on a filled database in the old one. And the migrations
after them, on the database those made.

The tests follow the database from step to step, so their order in this file matters: first a migration that fails
and has to leave everything as it was, then the same one for real, then what it made.
"""
import asyncio
from contextlib import redirect_stdout
from datetime import UTC, datetime, timedelta
import io
import time

from alembic import command
from cryptography.fernet import Fernet
import pytest
from sqlalchemy import Enum, text
from sqlalchemy.exc import DBAPIError, IntegrityError

from app.core.db import create_engine_for_url
from app.core.key_lock import KeySecretError, fingerprint_of, unlock_key
from app.models import ACTIONS, AuditRecord, Base
from app.services.audit import audit_rows, describe_record
from tests.conftest import TEST_DATABASE_URL, alembic_config, build_tables
from tests.old_database import KEY_SECRET, LAST_OLD_MIGRATION, fill_old_database

# Its own database, because the other tests need the newest tables.
DATABASE_URL = f"{TEST_DATABASE_URL}_migrations"

MOMENT_OF_THE_CHANGE = "the moment of the change"


def _run(action):
    """Do this with a connection to the migrations' database, and save it."""

    async def connected():
        engine = create_engine_for_url(DATABASE_URL)
        try:
            async with engine.begin() as conn:
                return await action(conn)
        finally:
            await engine.dispose()

    return asyncio.run(connected())


def _migrate(revision):
    command.upgrade(alembic_config(DATABASE_URL), revision)


def _check_that_a_view_on_an_old_table_stops_it(table, revision):
    """The old tables go last, so by then everything else is done, and all of it has to be undone."""
    _run(lambda conn: conn.execute(text(f"CREATE VIEW made_by_hand AS SELECT * FROM {table}")))
    try:
        before = _run(_whole_database)
        with pytest.raises(DBAPIError, match="other objects depend on"):
            _migrate(revision)
        assert _run(_whole_database) == before
    finally:
        _run(lambda conn: conn.execute(text("DROP VIEW made_by_hand")))


async def _query(conn, query) -> list[tuple]:
    return [tuple(row) for row in await conn.execute(text(query))]


async def _rows_of_every_table(conn) -> dict[str, list]:
    tables = await _query(conn, "SELECT tablename FROM pg_tables WHERE schemaname = 'public' ORDER BY 1")
    return {table: await _query(conn, f'SELECT t::text FROM "{table}" t ORDER BY 1') for (table,) in tables}


async def _whole_database(conn) -> list:
    """Every row, and how every table is built."""
    return [await _rows_of_every_table(conn)] + [
        await _query(conn, query)
        for query in (
            "SELECT nspname FROM pg_namespace WHERE nspname NOT LIKE 'pg_%' ORDER BY 1",
            "SELECT to_jsonb(c)::text FROM information_schema.columns c WHERE table_schema = 'public' ORDER BY 1",
            "SELECT conrelid::regclass::text, conname::text, pg_get_constraintdef(oid) FROM pg_constraint ORDER BY 1, 2",
            "SELECT indexdef FROM pg_indexes WHERE schemaname = 'public' ORDER BY 1",
            "SELECT pg_get_triggerdef(oid) FROM pg_trigger WHERE NOT tgisinternal ORDER BY 1",
            "SELECT proname::text FROM pg_proc WHERE pronamespace = 'public'::regnamespace ORDER BY 1",
            "SELECT typname::text FROM pg_type WHERE typtype = 'e' ORDER BY 1",
            "SELECT sequencename::text, last_value FROM pg_sequences ORDER BY 1",
        )
    ]


@pytest.fixture
async def conn():
    """A connection whose changes aren't saved."""
    engine = create_engine_for_url(DATABASE_URL)
    async with engine.connect() as connection:
        yield connection
    await engine.dispose()


@pytest.fixture(scope="module")
def old_database():
    """The filled old database. Gives the rows of every table, as text."""
    build_tables(DATABASE_URL, LAST_OLD_MIGRATION)
    _run(fill_old_database)
    return _run(_rows_of_every_table)


# --- What holds for every migration ---


def test_a_database_without_test_in_its_name_is_never_emptied():
    with pytest.raises(RuntimeError, match="must name a test database, not 'llm_gateway_unknown'"):
        build_tables("postgresql+asyncpg://sanjeev@localhost:5432/llm_gateway_unknown")


def test_the_models_are_what_the_migrations_build():
    command.check(alembic_config(TEST_DATABASE_URL))  # raises if a table, column, link or index differs


async def test_the_enums_have_the_models_values_in_the_same_order(engine):
    in_the_models = {
        column.type.name: column.type.enums
        for table in Base.metadata.tables.values()
        for column in table.columns
        if isinstance(column.type, Enum)
    }
    async with engine.connect() as conn:
        in_the_database = await _query(
            conn, "SELECT enumtypid::regtype::text, array_agg(enumlabel::text ORDER BY enumsortorder)"
            " FROM pg_enum GROUP BY 1"
        )
    assert in_the_models and dict(in_the_database) == in_the_models


async def test_the_database_sets_modified_at_in_every_table_that_has_it(engine):
    async with engine.connect() as conn:
        with_the_column = await _query(
            conn, "SELECT table_name::text FROM information_schema.columns WHERE column_name = 'modified_at'"
        )
        with_the_rule = await _query(
            conn, "SELECT tgrelid::regclass::text FROM pg_trigger WHERE tgname = 'set_modified_at'"
        )
    assert with_the_column and sorted(with_the_column) == sorted(with_the_rule)


# --- Task 118: ai_providers, apps, developers, app_developers ---

STEP_118 = "0013_providers_apps_developers"
NEW_COLUMNS = {
    "ai_providers": ["id", "name", "is_down"],
    "apps": [
        "id", "name", "max_requests_per_minute", "max_tokens_per_minute", "max_running_requests", "is_deleted",
    ],
    "developers": ["id", "name", "email"],
    "app_developers": ["id", "app_id", "developer_id"],
}


def test_118_the_first_row_of_an_empty_table_gets_id_1():
    build_tables(DATABASE_URL, STEP_118)

    async def add_app(conn):
        return await conn.scalar(text("INSERT INTO apps (name) VALUES ('Pilot') RETURNING id"))

    assert _run(add_app) == 1


def test_118_a_row_that_is_lost_while_copying_stops_it_and_changes_nothing(old_database, monkeypatch):
    # The migrations' shared steps. Alembic puts them on the path, so they can't be imported at the top.
    import table_rebuild

    create_table = table_rebuild.create_table

    def create_a_table_that_loses_a_row(name, *columns):
        create_table(name, *columns)
        if name == "app_developers":  # the last one, so the others are done by then
            table_rebuild.op.execute(
                "CREATE FUNCTION lose() RETURNS trigger LANGUAGE plpgsql AS 'BEGIN RETURN NULL; END'"
            )
            table_rebuild.op.execute(
                "CREATE TRIGGER lose BEFORE INSERT ON app_developers"
                " FOR EACH ROW WHEN (NEW.id = 3) EXECUTE FUNCTION lose()"
            )

    monkeypatch.setattr(table_rebuild, "create_table", create_a_table_that_loses_a_row)
    before = _run(_whole_database)

    with pytest.raises(RuntimeError, match="developer_app has 5 rows, but 4 were copied to app_developers"):
        _migrate(STEP_118)

    assert _run(_whole_database) == before


def test_118_something_that_still_hangs_on_an_old_table_stops_it_and_changes_nothing(old_database):
    _check_that_a_view_on_an_old_table_stops_it("companies", STEP_118)


@pytest.fixture(scope="module")
def after_118(old_database):
    """The filled database after the step. Gives when it began and ended."""
    began = datetime.now(UTC)
    _migrate(STEP_118)
    return began, datetime.now(UTC)


def _december(day, hour=10, minute=0):
    return datetime(2026, 12, day, hour, minute, tzinfo=UTC)


@pytest.mark.parametrize(
    ("table", "expected"),
    [
        (
            "ai_providers",
            [
                (1, "anthropic", True, MOMENT_OF_THE_CHANGE),
                (2, "northwind", False, MOMENT_OF_THE_CHANGE),
                (3, "openai", False, MOMENT_OF_THE_CHANGE),
            ],
        ),
        (
            "apps",
            [
                (2, "Survey chat", 60, 60000, 5, False, _december(5)),
                (5, 'Old: "pilot" (50%)', 1, 2147483647, 7, True, _december(6)),
                (9, "Café & Söhne's {bot}", 10, 2000, 1, False, MOMENT_OF_THE_CHANGE),
            ],
        ),
        (
            "developers",
            [
                (3, "Sam", "Sam.New@Example.com", _december(5, 10, 1)),  # two emails ago
                (4, "Sam", "sam@example.com", _december(8)),  # not when the other Sam had this email
                (7, "Zoë O'Neil", "zoe@example.com", _december(5, 10, 2)),  # the first time, under another name
                (8, "Lea", "lea@example.com", MOMENT_OF_THE_CHANGE),
                (12, "Ann", "ann@example.com", MOMENT_OF_THE_CHANGE),
            ],
        ),
        (
            "app_developers",
            [
                (1, 2, 3, _december(5, 10, 1)),
                (2, 9, 3, _december(7, 11)),
                (3, 2, 4, _december(8)),
                (4, 2, 7, _december(11)),  # the last time she was added
                (5, 9, 8, MOMENT_OF_THE_CHANGE),
            ],
        ),
    ],
)
async def test_118_every_row_has_its_values_and_dates(after_118, conn, table, expected):
    began, ended = after_118
    rows = []
    for *values, created_at, modified_at in await _query(conn, f"SELECT * FROM {table} ORDER BY id"):
        assert modified_at == created_at
        rows.append((*values, MOMENT_OF_THE_CHANGE if began <= created_at <= ended else created_at))
    assert rows == expected


async def test_118_the_columns_are_in_the_picked_order_and_nothing_old_is_left(after_118, conn):
    for table, columns in NEW_COLUMNS.items():
        rows = await conn.execute(text(f"SELECT * FROM {table}"))
        assert list(rows.keys()) == [*columns, "created_at", "modified_at"]
    assert await _query(conn, "SELECT nspname FROM pg_namespace WHERE nspname = 'old_tables'") == []
    old_names = "relname LIKE '%companies%' OR relname LIKE '%developer_app%'"
    assert await _query(conn, f"SELECT relname FROM pg_class WHERE {old_names}") == []


async def test_118_the_other_tables_keep_every_row(old_database, after_118, conn):
    rebuilt = {"companies", "apps", "developers", "developer_app", "alembic_version"}
    now = await _rows_of_every_table(conn)
    others = old_database.keys() - rebuilt
    assert len(others) == 8
    assert {table: now[table] for table in others} == {table: old_database[table] for table in others}


async def test_118_all_links_point_at_the_new_tables(after_118, conn):
    links = await _query(
        conn,
        "SELECT conrelid::regclass::text, pg_get_constraintdef(oid) FROM pg_constraint WHERE contype = 'f'"
        " AND confrelid::regclass::text IN ('ai_providers', 'apps', 'developers') ORDER BY 1, 2",
    )
    assert links == [
        ("app_developers", "FOREIGN KEY (app_id) REFERENCES apps(id)"),
        ("app_developers", "FOREIGN KEY (developer_id) REFERENCES developers(id)"),
        ("audit_records", "FOREIGN KEY (app_id) REFERENCES apps(id)"),
        ("audit_records", "FOREIGN KEY (company) REFERENCES ai_providers(name)"),
        ("budgets", "FOREIGN KEY (app_id) REFERENCES apps(id)"),
        ("budgets", "FOREIGN KEY (company) REFERENCES ai_providers(name)"),
        ("keys", "FOREIGN KEY (app_id) REFERENCES apps(id)"),
        ("parts", "FOREIGN KEY (company) REFERENCES ai_providers(name)"),
    ]


# Before the refusals below: a refused row uses up an id too.
@pytest.mark.parametrize(
    ("new_row", "expected"),
    [
        ("INSERT INTO ai_providers (name) VALUES ('new')", (4, "new", False)),
        ("INSERT INTO apps (name) VALUES ('New')", (10, "New", 60, 60000, 5, False)),
        ("INSERT INTO developers (name, email) VALUES ('Sam', 'new@example.com')", (13, "Sam", "new@example.com")),
        ("INSERT INTO app_developers (app_id, developer_id) VALUES (2, 12)", (6, 2, 12)),
    ],
)
async def test_118_a_new_row_gets_the_next_id_and_the_defaults(after_118, conn, new_row, expected):
    *values, created_at, modified_at = (await conn.execute(text(f"{new_row} RETURNING *"))).one()
    assert tuple(values) == expected
    assert created_at == modified_at == await conn.scalar(text("SELECT now()"))


@pytest.mark.parametrize(
    ("change", "rule"),
    [
        ("INSERT INTO ai_providers (name) VALUES ('openai')", "one_provider_per_name"),
        ("INSERT INTO apps (name) VALUES ('survey-chat')", "one_app_per_simple_name"),
        ("INSERT INTO apps (name) VALUES ('old pilot 50')", "one_app_per_simple_name"),  # a deleted app's
        ("INSERT INTO apps (name) VALUES ('In-valid')", "app_name_allowed"),
        ("INSERT INTO apps (name) VALUES ('!?')", "app_name_allowed"),
        ("UPDATE apps SET max_requests_per_minute = 0", "app_limits_above_zero"),
        ("UPDATE apps SET max_tokens_per_minute = 0", "app_limits_above_zero"),
        ("UPDATE apps SET max_running_requests = 0", "app_limits_above_zero"),
        ("INSERT INTO developers (name, email) VALUES ('X', 'SAM@example.com')", "one_developer_per_email"),
        ("INSERT INTO app_developers (app_id, developer_id) VALUES (2, 7)", "developer_once_per_app"),
        ("INSERT INTO app_developers (app_id, developer_id) VALUES (3, 7)", "app_developers_app_id_fkey"),
        ("INSERT INTO app_developers (app_id, developer_id) VALUES (2, 5)", "app_developers_developer_id_fkey"),
    ],
)
async def test_118_each_rule_still_refuses(after_118, conn, change, rule):
    with pytest.raises(IntegrityError, match=rule):
        await conn.execute(text(change))


async def test_118_modified_at_is_the_moment_of_the_last_change_whatever_is_typed(after_118, conn):
    added = "INSERT INTO apps (name, created_at, modified_at) VALUES ('New', '2020-01-01', '2021-01-01')"
    created_at, modified_at = (await conn.execute(text(f"{added} RETURNING created_at, modified_at"))).one()
    assert modified_at == created_at

    for change in ("name = 'Newer'", "modified_at = '2021-01-01'"):
        started = await conn.scalar(text("SELECT clock_timestamp()"))
        changed = f"UPDATE apps SET {change} WHERE created_at = '2020-01-01' RETURNING created_at, modified_at"
        row = (await conn.execute(text(changed))).one()
        assert row.created_at == created_at
        assert started < row.modified_at < started + timedelta(minutes=1)


async def test_118_an_old_record_about_someone_who_is_gone_is_nobodys(after_118, conn):
    """Kim was dropped with her last app, as it was before task 117. Then Lea had Kim's email for a while."""
    from table_rebuild import developers_in_audit

    await conn.execute(
        text(
            """
            INSERT INTO audit_records (id, what, developer_name, developer_email, "from", "to", "when") VALUES
                (101, 'developer added', 'Kim', 'kim@example.com', NULL, NULL, now()),
                (102, 'developer email changed', 'Lea', 'l@example.com', 'l@example.com', 'KIM@example.com', now()),
                (103, 'developer added', 'Lea', 'kim@example.com', NULL, NULL, now()),
                (104, 'developer email changed', 'Lea', 'kim@example.com', 'kim@example.com', 'Lea@example.com', now()),
                (105, 'developer removed', 'Kim', 'gone@example.com', NULL, NULL, now())
            """
        )
    )
    found = await _query(conn, developers_in_audit("audit_records", "developers"))
    lea, nobody = 8, None
    assert sorted(found) == [
        (2, 3), (3, 7), (6, 3), (7, 3), (8, 4), (9, 3), (11, 7), (14, 7), (15, 7),
        (101, nobody), (102, lea), (103, lea), (104, lea), (105, nobody),
    ]


# --- Task 119: dashboard_users, logins ---

STEP_119 = "0014_dashboard_users_logins"


def test_119_something_that_still_hangs_on_an_old_table_stops_it_and_changes_nothing(after_118):
    _check_that_a_view_on_an_old_table_stops_it("people", STEP_119)


@pytest.fixture(scope="module")
def after_119(after_118):
    _migrate(STEP_119)


async def test_119_everyone_has_their_values_in_the_order_they_signed_up(after_119, conn):
    users = await conn.execute(text("SELECT * FROM dashboard_users ORDER BY id"))
    assert list(users.keys()) == [
        "id", "username", "email", "password_hash", "role", "status", "created_at", "modified_at",
    ]
    assert [tuple(user) for user in users] == [
        (1, "Raj", "raj@example.com", "hash of Raj", "admin", "approved", _december(1, 9), _december(1, 9)),
        (2, "Eve", "eve@example.com", "hash of Eve", "viewer", "rejected", _december(2, 8), _december(2, 8)),
        (3, "mia", "Mia@Example.com", "hash of mia", "viewer", "approved", _december(2, 9), _december(2, 9)),
        (4, 'a/b?c "d"', "odd@example.com", "hash of odd", "viewer", "waiting", _december(3, 9), _december(3, 9)),
        (5, "Tom", "tom@example.com", "hash of Tom", "viewer", "removed", _december(4, 9), _december(4, 9)),
    ]


async def test_119_every_login_is_still_the_same_persons_with_the_same_secret(after_119, conn):
    logins = await conn.execute(text("SELECT * FROM logins ORDER BY id"))
    assert list(logins.keys()) == [
        "id", "dashboard_user_id", "cookie_secret", "last_used_at", "created_at", "modified_at",
    ]
    assert [tuple(login) for login in logins] == [
        (1, 1, "cookie-2", _december(20, 11), _december(19, 9), _december(19, 9)),
        (2, 1, "cookie-1", _december(20, 10), _december(20, 9), _december(20, 9)),
        (3, 3, "cookie-3", _december(20, 9, 30), _december(20, 9, 30), _december(20, 9, 30)),
    ]


# Before the refusals below: a refused row uses up an id too.
async def test_119_a_new_row_gets_the_next_id(after_119, conn):
    new_user = "INSERT INTO dashboard_users (username, email, password_hash, role, status)"
    new_login = "INSERT INTO logins (dashboard_user_id, cookie_secret, last_used_at)"
    zoe = "('Zoe', 'z@example.com', 'hash', 'viewer', 'waiting')"
    assert await _query(conn, f"{new_user} VALUES {zoe} RETURNING id") == [(6,)]
    assert await _query(conn, f"{new_login} VALUES (6, 'cookie-4', now()) RETURNING id") == [(4,)]


@pytest.mark.parametrize(
    ("change", "rule"),
    [
        ("UPDATE dashboard_users SET username = 'RAJ' WHERE id = 2", "one_user_per_username"),
        ("UPDATE dashboard_users SET email = 'mia@example.com' WHERE id = 2", "one_user_per_email"),
        ("UPDATE dashboard_users SET role = 'owner'", "invalid input value for enum dashboard_user_role"),
        ("UPDATE dashboard_users SET status = 'blocked'", "invalid input value for enum dashboard_user_status"),
        ("UPDATE logins SET cookie_secret = 'cookie-1' WHERE id = 1", "one_login_per_cookie_secret"),
        ("UPDATE logins SET dashboard_user_id = 9", "logins_dashboard_user_id_fkey"),
        ("DELETE FROM dashboard_users WHERE id = 1", "logins_dashboard_user_id_fkey"),
    ],
)
async def test_119_each_rule_still_refuses(after_119, conn, change, rule):
    with pytest.raises(DBAPIError, match=rule):
        await conn.execute(text(change))


# --- Task 120: gateway_keys ---

STEP_120 = "0015_gateway_keys"


def _check_that_it_stops(error, message):
    before = _run(_whole_database)
    with pytest.raises(error, match=message):
        _migrate(STEP_120)
    assert _run(_whole_database) == before


@pytest.mark.parametrize(
    ("secret", "error", "message"),
    [
        (Fernet.generate_key().decode(), RuntimeError, "None of the 4 keys can be unlocked"),
        ("", KeySecretError, "GATEWAY_KEY_SECRET is not set"),
    ],
    ids=["wrong", "missing"],
)
def test_120_the_wrong_secret_stops_it_and_changes_nothing(after_119, monkeypatch, secret, error, message):
    monkeypatch.setenv("GATEWAY_KEY_SECRET", secret)
    _check_that_it_stops(error, message)


def test_120_the_same_key_twice_stops_it_and_is_not_in_the_message(after_119, monkeypatch):
    monkeypatch.setenv("GATEWAY_KEY_SECRET", KEY_SECRET)
    copy = "INSERT INTO keys (id, key, app_id, cancelled) SELECT 99, key, app_id, true FROM keys WHERE id = 1"
    _run(lambda conn: conn.execute(text(copy)))
    try:
        _check_that_it_stops(RuntimeError, "^Keys 1 and 99 are the same key. Nothing was changed.$")
    finally:
        _run(lambda conn: conn.execute(text("DELETE FROM keys WHERE id = 99")))


def test_120_something_that_still_hangs_on_the_old_table_stops_it_and_changes_nothing(after_119, monkeypatch):
    monkeypatch.setenv("GATEWAY_KEY_SECRET", KEY_SECRET)
    _check_that_a_view_on_an_old_table_stops_it("keys", STEP_120)


@pytest.fixture(scope="module")
def after_120(after_119):
    """Gives the rows of every table before the step, when it began and ended, and what it printed."""
    before = _run(_rows_of_every_table)
    began = datetime.now(UTC)
    with pytest.MonkeyPatch.context() as patch, redirect_stdout(io.StringIO()) as printed:
        patch.setenv("GATEWAY_KEY_SECRET", KEY_SECRET)
        _migrate(STEP_120)
    return before, began, datetime.now(UTC), printed.getvalue()


async def test_120_every_key_is_still_its_apps_and_has_its_own_fingerprint(after_120, conn):
    _, began, ended, _ = after_120
    rows = await conn.execute(text("SELECT * FROM gateway_keys ORDER BY id"))
    assert list(rows.keys()) == [
        "id", "app_id", "encrypted_key", "key_fingerprint", "is_cancelled", "created_at", "modified_at",
    ]
    found = []
    for key_id, app_id, encrypted_key, fingerprint, is_cancelled, created_at, modified_at in rows:
        assert modified_at == created_at
        made = MOMENT_OF_THE_CHANGE if began <= created_at <= ended else created_at
        plain_key = unlock_key(encrypted_key, KEY_SECRET) if fingerprint else None
        assert fingerprint == (plain_key and fingerprint_of(plain_key, KEY_SECRET))
        found.append((key_id, app_id, plain_key, is_cancelled, made))
    assert found == [
        (1, 2, "gw_first", True, _december(5, 10, 3)),
        (4, 2, "gw_second", False, _december(10)),
        (6, 5, None, True, MOMENT_OF_THE_CHANGE),  # can't be unlocked
        (7, 9, "gw_fourth", False, MOMENT_OF_THE_CHANGE),
    ]


async def test_120_a_key_that_cannot_be_unlocked_is_kept_and_only_its_id_is_printed(after_120, conn):
    before, _, _, printed = after_120
    [(encrypted_key,)] = await _query(conn, "SELECT encrypted_key FROM gateway_keys WHERE id = 6")
    assert encrypted_key in str(before["keys"])
    assert printed == (
        "These keys can't be unlocked with GATEWAY_KEY_SECRET: [6]. They got no fingerprint, so from now on they're"
        " refused for good, also if another secret is put in .env. If you didn't expect this, go back to the backup.\n"
    )


async def test_120_the_other_tables_keep_every_row_and_point_at_the_new_one(after_120, conn):
    now = await _rows_of_every_table(conn)
    others = after_120[0].keys() - {"keys", "alembic_version"}
    assert now.keys() - {"alembic_version"} == others | {"gateway_keys"}
    assert {table: now[table] for table in others} == {table: after_120[0][table] for table in others}
    assert await _query(
        conn,
        "SELECT conrelid::regclass::text, pg_get_constraintdef(oid) FROM pg_constraint WHERE contype = 'f'"
        " AND confrelid = 'gateway_keys'::regclass ORDER BY 1",
    ) == [
        ("audit_records", "FOREIGN KEY (key_id) REFERENCES gateway_keys(id)"),
        ("requests", "FOREIGN KEY (key_id) REFERENCES gateway_keys(id)"),
    ]


# Before the refusals below: a refused row uses up an id too.
async def test_120_a_new_row_gets_the_next_id(after_120, conn):
    new_key = "INSERT INTO gateway_keys (app_id, encrypted_key) VALUES (5, 'locked') RETURNING id, is_cancelled"
    assert await _query(conn, new_key) == [(8, False)]


@pytest.mark.parametrize(
    ("change", "rule"),
    [
        ("UPDATE gateway_keys SET is_cancelled = false WHERE id = 1", "one_working_key_per_app"),
        ("UPDATE gateway_keys SET key_fingerprint = 'the same'", "one_key_per_fingerprint"),
        ("UPDATE gateway_keys SET app_id = 3 WHERE id = 7", "gateway_keys_app_id_fkey"),
        ("DELETE FROM gateway_keys WHERE id = 7", "requests_key_id_fkey"),
    ],
)
async def test_120_each_rule_still_refuses(after_120, conn, change, rule):
    with pytest.raises(IntegrityError, match=rule):
        await conn.execute(text(change))


# --- Task 121: budgets, budget_months ---

STEP_121 = "0016_budgets"


def test_121_something_that_still_hangs_on_an_old_table_stops_it_and_changes_nothing(after_120):
    _check_that_a_view_on_an_old_table_stops_it("budget_months", STEP_121)


@pytest.fixture(scope="module")
def after_121(after_120):
    """Migrated on a computer in Berlin, where the day begins at another time than in the database's own time zone.

    Gives the rows of every table before the step, and the budgets and months as they were.
    """

    async def old_values(conn):
        return [
            await _query(conn, f"SELECT ROW({columns})::text FROM {table} ORDER BY id")
            for table, columns in (
                ("budgets", "id, app_id, company, monthly_amount, alert_amount"),
                ("budget_months", "id, budget_id, starts_on, added, carried_over, spent, reserved, alert_sent"),
            )
        ]

    before = _run(_rows_of_every_table), *_run(old_values)
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv("TZ", "Europe/Berlin")
        time.tzset()
        _migrate(STEP_121)
    time.tzset()
    return before


async def test_121_every_budget_has_its_ids_and_amounts_to_the_last_decimal(after_121, conn):
    _, old_budgets, old_months = after_121
    assert (len(old_budgets), len(old_months)) == (4, 5)
    # As text, so that 10.50 and 10.5 would differ too.
    assert old_budgets == await _query(
        conn,
        "SELECT ROW(b.id, app_id, p.name, monthly_amount, alert_below_amount)::text"
        " FROM budgets b JOIN ai_providers p ON p.id = ai_provider_id ORDER BY b.id",
    )
    assert old_months == await _query(
        conn,
        "SELECT ROW(id, budget_id, month_starts_on, added_amount, carried_over_amount, spent_amount, reserved_amount,"
        " is_alert_sent)::text FROM budget_months ORDER BY id",
    )


async def test_121_the_columns_are_in_the_picked_order(after_121, conn):
    for table, columns in {
        "budgets": ["id", "app_id", "ai_provider_id", "monthly_amount", "alert_below_amount"],
        "budget_months": [
            "id", "budget_id", "month_starts_on", "added_amount", "carried_over_amount", "spent_amount",
            "reserved_amount", "is_alert_sent",
        ],
    }.items():
        rows = await conn.execute(text(f"SELECT * FROM {table}"))
        assert list(rows.keys()) == [*columns, "created_at", "modified_at"]


async def test_121_a_budget_is_as_old_as_its_app_and_a_month_as_its_first_day(after_121, conn):
    assert await _query(
        conn,
        "SELECT b.id FROM budgets b JOIN apps a ON a.id = b.app_id"
        " WHERE b.created_at = a.created_at AND b.modified_at = a.created_at ORDER BY 1",
    ) == [(1,), (2,), (5,), (6,)]
    # In Berlin, the day begins at 22:00 UTC in summer and at 23:00 UTC in winter.
    assert await _query(conn, "SELECT id, created_at FROM budget_months ORDER BY id") == [
        (1, _december(29, 23) - timedelta(days=30)),
        (2, _december(29, 23)),
        (4, datetime(2026, 7, 30, 22, tzinfo=UTC)),
        (6, _december(14, 23)),
        (9, datetime(2026, 7, 31, 22, tzinfo=UTC)),
    ]
    assert await _query(conn, "SELECT id FROM budget_months WHERE modified_at <> created_at") == []


async def test_121_the_other_tables_keep_every_row_and_requests_point_at_the_new_months(after_121, conn):
    now = await _rows_of_every_table(conn)
    before = after_121[0]
    others = before.keys() - {"budgets", "budget_months", "alembic_version"}
    assert now.keys() == before.keys()
    assert {table: now[table] for table in others} == {table: before[table] for table in others}
    assert await _query(
        conn,
        "SELECT conrelid::regclass::text, pg_get_constraintdef(oid) FROM pg_constraint WHERE contype = 'f'"
        " AND 'budgets budget_months' LIKE '%' || confrelid::regclass::text || '%' ORDER BY 1",
    ) == [
        ("budget_months", "FOREIGN KEY (budget_id) REFERENCES budgets(id)"),
        ("requests", "FOREIGN KEY (budget_month_id) REFERENCES budget_months(id)"),
    ]


# Before the refusals below: a refused row uses up an id too.
async def test_121_a_new_row_gets_the_next_id_and_the_defaults(after_121, conn):
    new_budget = "INSERT INTO budgets (app_id, ai_provider_id, monthly_amount) VALUES (9, 2, 1) RETURNING id"
    assert await _query(conn, new_budget) == [(7,)]
    new_month = (
        "INSERT INTO budget_months (budget_id, month_starts_on, added_amount) VALUES (7, '2026-12-01', 1)"
        " RETURNING id, carried_over_amount, spent_amount, reserved_amount, is_alert_sent"
    )
    assert await _query(conn, new_month) == [(10, 0, 0, 0, False)]


@pytest.mark.parametrize(
    ("change", "rule"),
    [
        ("UPDATE budgets SET ai_provider_id = 3 WHERE id = 2", "one_budget_per_app_provider"),
        ("UPDATE budgets SET ai_provider_id = 4 WHERE id = 1", "budgets_ai_provider_id_fkey"),
        ("UPDATE budgets SET app_id = 3 WHERE id = 1", "budgets_app_id_fkey"),
        ("UPDATE budget_months SET month_starts_on = '2026-12-30' WHERE id = 1", "one_month_per_budget_start"),
        ("UPDATE budget_months SET budget_id = 3", "budget_months_budget_id_fkey"),
        ("DELETE FROM budget_months WHERE id = 1", "requests_budget_month_id_fkey"),
    ],
)
async def test_121_each_rule_still_refuses(after_121, conn, change, rule):
    with pytest.raises(IntegrityError, match=rule):
        await conn.execute(text(change))


# --- Task 122: requests, request_attempts ---

STEP_122 = "0017_requests"


def test_122_something_that_still_hangs_on_an_old_table_stops_it_and_changes_nothing(after_121):
    _check_that_a_view_on_an_old_table_stops_it("parts", STEP_122)


@pytest.fixture(scope="module")
def after_122(after_121):
    """The filled database after the step. Gives the rows of every table before it, and the requests and attempts."""

    async def old_values(conn):
        return (
            await _query(
                conn,
                "SELECT ROW(request_id, key_id, budget_month_id, prompt, reply, reserved_amount, received_at, status,"
                " reason, sent_at)::text FROM requests ORDER BY sent_at, request_id",
            ),
            await _query(
                conn,
                "SELECT ROW(id, request_id, company, model, tokens_in, tokens_out, input_price, output_price,"
                " real_cost, demo_cost, error, ended_at, failed, started_at)::text FROM parts ORDER BY id",
            ),
        )

    before = _run(_rows_of_every_table), *_run(old_values)
    _migrate(STEP_122)
    return before


async def test_122_every_request_keeps_its_values_and_is_numbered_in_the_order_sent(after_122, conn):
    _, old_requests, _ = after_122
    assert old_requests == await _query(
        conn,
        "SELECT ROW(request_code, gateway_key_id, budget_month_id, prompt, reply, reserved_amount, replied_at, status,"
        " status_reason, created_at)::text FROM requests ORDER BY id",
    )
    # The last two were sent at the same moment.
    assert await _query(conn, "SELECT id, request_code FROM requests ORDER BY id") == [
        (1, "invalid_20261219_090000_cccc"),
        (2, "survey-chat_20261220_090000_aaaa"),
        (3, "cafe_20261221_090000_dddd"),
        (4, "survey-chat_20261221_090000_bbbb"),
    ]


async def test_122_every_attempt_keeps_its_request_and_its_costs_to_the_last_decimal(after_122, conn):
    _, _, old_attempts = after_122
    # As text, so that 1.000 and 1 would differ too.
    assert old_attempts == await _query(
        conn,
        "SELECT ROW(a.id, request_code, name, model_name, input_tokens, output_tokens, input_price_per_million,"
        " output_price_per_million, real_cost, demo_cost, error_message, ended_at, is_failed, a.created_at)::text"
        " FROM request_attempts a JOIN requests r ON r.id = request_id JOIN ai_providers p ON p.id = ai_provider_id"
        " ORDER BY a.id",
    )
    totals = "SELECT count(*), sum(real_cost)::text, sum(demo_cost)::text FROM request_attempts"
    assert await _query(conn, totals) == [(4, "2147.483665200", "1.009100000000000000001")]


async def test_122_the_columns_are_in_the_picked_order(after_122, conn):
    for table, columns in {
        "requests": [
            "id", "gateway_key_id", "budget_month_id", "request_code", "prompt", "reply", "reserved_amount",
            "replied_at", "status", "status_reason",
        ],
        "request_attempts": [
            "id", "request_id", "ai_provider_id", "model_name", "input_tokens", "output_tokens",
            "input_price_per_million", "output_price_per_million", "real_cost", "demo_cost", "error_message",
            "ended_at", "is_failed",
        ],
    }.items():
        rows = await conn.execute(text(f"SELECT * FROM {table}"))
        assert list(rows.keys()) == [*columns, "created_at", "modified_at"]
        assert await _query(conn, f"SELECT id FROM {table} WHERE modified_at <> created_at") == []


async def test_122_the_other_tables_keep_every_row(after_122, conn):
    now = await _rows_of_every_table(conn)
    before = after_122[0]
    others = before.keys() - {"requests", "parts", "alembic_version"}
    assert now.keys() - {"alembic_version"} == others | {"requests", "request_attempts"}
    assert {table: now[table] for table in others} == {table: before[table] for table in others}


# Before the refusals below: a refused row uses up an id too.
async def test_122_a_new_row_gets_the_next_id_and_the_defaults(after_122, conn):
    new_request = "INSERT INTO requests (request_code, prompt, status) VALUES ('new', '', 'started') RETURNING id"
    assert await _query(conn, new_request) == [(5,)]
    new_attempt = "INSERT INTO request_attempts (request_id, ai_provider_id) VALUES (5, 1) RETURNING id, is_failed"
    assert await _query(conn, new_attempt) == [(9, False)]


@pytest.mark.parametrize(
    ("change", "rule"),
    [
        ("UPDATE requests SET request_code = 'cafe_20261221_090000_dddd' WHERE id = 1", "one_request_per_code"),
        ("UPDATE requests SET request_code = NULL", "request_code"),
        ("UPDATE requests SET gateway_key_id = 3 WHERE id = 1", "requests_gateway_key_id_fkey"),
        ("UPDATE requests SET budget_month_id = 3 WHERE id = 1", "requests_budget_month_id_fkey"),
        ("UPDATE requests SET status = 'Done'", "request_status"),
        ("UPDATE request_attempts SET ai_provider_id = 4", "request_attempts_ai_provider_id_fkey"),
        ("DELETE FROM requests WHERE id = 2", "request_attempts_request_id_fkey"),
    ],
)
async def test_122_each_rule_still_refuses(after_122, conn, change, rule):
    with pytest.raises(DBAPIError, match=rule):
        await conn.execute(text(change))


# --- Task 123: audit_records ---

STEP_123 = "0018_audit_records"


def test_123_something_that_still_hangs_on_the_old_table_stops_it_and_changes_nothing(after_122):
    _check_that_a_view_on_an_old_table_stops_it("audit_records", STEP_123)


@pytest.mark.parametrize(
    ("columns", "values", "message"),
    [
        ("what, person", "'person approved', 'Kim'", r"someone who isn't in the database: \[101\]"),
        ("what, who", "'app added', 'Kim'", r"someone who isn't in the database: \[101\]"),
        (
            "what, developer_name, developer_email", "'developer added', 'Kim', 'kim@example.com'",
            r"someone who isn't in the database: \[101\]",
        ),
        ("what", "'app painted'", 'audit_record_action: "app_painted"'),
    ],
)
def test_123_a_record_that_cannot_be_moved_is_named_and_nothing_changes(after_122, columns, values, message):
    def change(*statements):
        async def all_of_them(conn):
            for statement in statements:
                await conn.execute(text(statement))

        _run(all_of_them)

    change(f"""INSERT INTO audit_records (id, {columns}, "when") VALUES (101, {values}, now())""")
    try:
        before = _run(_whole_database)
        with pytest.raises((RuntimeError, DBAPIError), match=message):
            _migrate(STEP_123)
        assert _run(_whole_database) == before
    finally:
        # Also shows that the old table still has its rule: without it there would be nothing to switch off.
        change(
            "ALTER TABLE audit_records DISABLE TRIGGER audit_records_stay",
            "DELETE FROM audit_records WHERE id = 101",
            "ALTER TABLE audit_records ENABLE TRIGGER audit_records_stay",
        )


@pytest.fixture(scope="module")
def after_123(after_122):
    """The filled database after the step. Gives the rows of every table before it, and the audit's values."""

    async def old_values(conn):
        return await _query(
            conn, """SELECT id, app_id, key_id, "from", "to", "when" FROM audit_records ORDER BY id"""
        )

    before = _run(_rows_of_every_table), _run(old_values)
    _migrate(STEP_123)
    return before


async def test_123_every_record_keeps_its_id_values_and_moment(after_123, conn):
    assert after_123[1] == await _query(
        conn, "SELECT id, app_id, gateway_key_id, old_value, new_value, created_at FROM audit_records ORDER BY id"
    )


# Today's sentences are made with today's actions, so the database needs them all.
STEP_0019 = "0019_phase_2_audit_actions"
ACTIONS_OF_0019 = {"password_reset", "limit_changed", "default_model_changed"}


@pytest.fixture(scope="module")
def after_0019(after_123):
    """The filled database after the step. Gives the rows of every table before it."""
    before = _run(_rows_of_every_table)
    _migrate(STEP_0019)
    return before


async def test_123_every_record_says_what_it_said_with_todays_names(after_0019, conn):
    """All 23 actions that there were. 2 and 8 are about two people called Sam, and 3 and 11 about Zoë before her new
    name."""
    made = datetime(2026, 12, 10, 10, 0, tzinfo=UTC).astimezone()
    app, cafe, pilot = "Survey chat", "Café & Söhne's {bot}", 'Old: "pilot" (50%)'
    sam, zoe = "Sam (Sam.New@Example.com)", "Zoë O'Neil (zoe@example.com)"
    rows = (await conn.execute(audit_rows().order_by(AuditRecord.id))).all()
    assert {row.action for row in rows} == set(ACTIONS) - ACTIONS_OF_0019
    said = [describe_record(row) for row in rows]
    assert [(record["id"], record["who"], record["what"]) for record in said] == [
        (1, "Raj", f"Added {app}"),
        (2, "Raj", f"Added {sam} to {app}"),
        (3, "Raj", f"Added {zoe} to {app}"),
        (4, "Raj", f"Key created for {app}"),
        (5, "Raj", f"Added {pilot}"),
        (6, "Raj", "Sam's email"),
        (7, "Raj", f"Added {sam} to {cafe}"),
        (8, "Raj", f"Added Sam (sam@example.com) to {app}"),
        (9, "Raj", "Sam's email"),
        (11, "Tom", f"Removed {zoe} from {app}"),
        (12, "Tom", f"{app}'s key cancelled"),
        (13, "Tom", f"Key created for {app}"),
        (14, "Raj", "Zoë O'Neil's name"),
        (15, "Raj", f"Added {zoe} to {app}"),
        (16, "Raj", f"Deleted {pilot}"),
        (17, "Raj", "Anthropic marked down"),
        (18, None, "Anthropic found down"),
        (19, "Raj", "Blocked Eve"),
        (20, "Raj", f"{app}: OpenAI monthly amount"),
        (21, "Raj", "Blocked mia"),
        (22, "Raj", "Removed mia from the blocked list"),
        (23, "Raj", "Approved mia as Viewer"),
        (24, "Raj", "Tom's role"),
        (25, "Tom", "Set a new password for mia"),
        (26, "Raj", "Removed Tom"),
        (27, "Raj", "Approved Tom again"),
        (28, "Raj", f"Renamed {cafe}"),
        (29, "Raj", f"{app}'s key looked at (made 10 Dec 2026, {made:%H:%M})"),
        (30, "Raj", f"{cafe}: Anthropic alert level"),
        (31, "Raj", "Anthropic marked up"),
        (32, "Raj", "Northwind AI mode"),
    ]


async def test_123_the_columns_are_in_the_picked_order(after_123, conn):
    rows = await conn.execute(text("SELECT * FROM audit_records"))
    assert list(rows.keys()) == [
        "id", "done_by_id", "done_to_id", "developer_id", "app_id", "ai_provider_id", "gateway_key_id", "action",
        "old_value", "new_value", "created_at", "modified_at",
    ]
    assert await _query(conn, "SELECT id FROM audit_records WHERE modified_at <> created_at") == []


async def test_123_the_other_tables_keep_every_row(after_123, conn):
    now, before = await _rows_of_every_table(conn), after_123[0]
    others = before.keys() - {"audit_records", "alembic_version"}
    assert now.keys() == before.keys()
    assert {table: now[table] for table in others} == {table: before[table] for table in others}


async def test_123_a_new_record_gets_the_next_id(after_123, conn):
    assert await _query(conn, "INSERT INTO audit_records (action) VALUES ('app_added') RETURNING id") == [(33,)]


@pytest.mark.parametrize("change", ["UPDATE audit_records SET done_by_id = NULL", "DELETE FROM audit_records"])
async def test_123_a_record_cannot_be_changed_or_deleted_any_more(after_123, conn, change):
    with pytest.raises(DBAPIError, match="audit records can't be changed or deleted"):
        await conn.execute(text(change))


@pytest.mark.parametrize(
    "link", ["done_by_id", "done_to_id", "developer_id", "app_id", "ai_provider_id", "gateway_key_id"]
)
async def test_123_a_record_only_points_at_something_that_is_there(after_123, conn, link):
    with pytest.raises(DBAPIError, match=f"audit_records_{link}_fkey"):
        await conn.execute(text(f"INSERT INTO audit_records (action, {link}) VALUES ('app_added', 999)"))


# --- Phase 2's first commit: three more audit actions ---


async def test_0019_every_row_stays(after_0019, conn):
    now = await _rows_of_every_table(conn)
    del now["alembic_version"], after_0019["alembic_version"]
    assert now == after_0019


@pytest.mark.parametrize("action", sorted(ACTIONS_OF_0019))
async def test_0019_a_record_can_have_a_new_action(after_0019, conn, action):
    await conn.execute(text(f"INSERT INTO audit_records (action) VALUES ('{action}')"))
    assert await _query(conn, f"SELECT count(*) FROM audit_records WHERE action = '{action}'") == [(1,)]


# --- Task 67: request_attempts.failure_kind ---

STEP_0020 = "0020_failure_kind"
ATTEMPTS_AS_BEFORE = (
    "SELECT ROW(id, request_id, ai_provider_id, model_name, input_tokens, output_tokens, input_price_per_million,"
    " output_price_per_million, real_cost, demo_cost, error_message, ended_at, is_failed, created_at, modified_at)::text"
    " FROM request_attempts ORDER BY id"
)


def test_0020_something_that_still_hangs_on_the_old_table_stops_it_and_changes_nothing(after_0019):
    _check_that_a_view_on_an_old_table_stops_it("request_attempts", STEP_0020)


@pytest.fixture(scope="module")
def after_0020(after_0019):
    """The filled database after the step. Gives the rows of every table before it, and the attempts."""
    # One changed since it was made, so that its two dates differ.
    _run(lambda conn: conn.execute(text("UPDATE request_attempts SET is_failed = true WHERE id = 3")))
    before = _run(_rows_of_every_table), _run(lambda conn: _query(conn, ATTEMPTS_AS_BEFORE))
    _migrate(STEP_0020)
    return before


async def test_0020_every_attempt_keeps_its_values_and_dates_and_has_no_kind(after_0020, conn):
    assert len(after_0020[1]) == 4
    assert await _query(conn, ATTEMPTS_AS_BEFORE) == after_0020[1]
    assert await _query(conn, "SELECT id FROM request_attempts WHERE modified_at <> created_at") == [(3,)]
    assert await _query(conn, "SELECT id FROM request_attempts WHERE failure_kind IS NOT NULL") == []


async def test_0020_the_kind_stands_before_the_error(after_0020, conn):
    rows = await conn.execute(text("SELECT * FROM request_attempts"))
    assert list(rows.keys())[10:] == [
        "failure_kind", "error_message", "ended_at", "is_failed", "created_at", "modified_at",
    ]


async def test_0020_the_other_tables_keep_every_row(after_0020, conn):
    now, before = await _rows_of_every_table(conn), after_0020[0]
    others = before.keys() - {"request_attempts", "alembic_version"}
    assert now.keys() == before.keys()
    assert {table: now[table] for table in others} == {table: before[table] for table in others}


async def test_0020_a_new_attempt_gets_the_next_id_and_its_dates_are_still_set(after_0020, conn):
    new_attempt = "INSERT INTO request_attempts (request_id, ai_provider_id, failure_kind) VALUES (1, 1, 'too_fast')"
    assert await _query(conn, f"{new_attempt} RETURNING id, is_failed, modified_at = created_at") == [(9, False, True)]
    changed = "UPDATE request_attempts SET is_failed = true WHERE id = 1 RETURNING modified_at > created_at"
    assert await _query(conn, changed) == [(True,)]


async def test_0020_a_kind_that_is_not_one_of_the_six_is_refused(after_0020, conn):
    with pytest.raises(DBAPIError, match="request_attempt_failure_kind"):
        await conn.execute(text("UPDATE request_attempts SET failure_kind = 'broken'"))


# --- Task 68: reserved_amount and budget_month_id move from requests to request_attempts ---

STEP_0021 = "0021_money_per_try"
REQUESTS_AS_BEFORE = (
    "SELECT ROW(id, gateway_key_id, request_code, prompt, reply, replied_at, status, status_reason, created_at,"
    " modified_at)::text FROM requests ORDER BY id"
)
# The amounts as text, so that 0.5 and 0.50 would differ too.
MONEY_BY_STATUS = (
    "SELECT r.status::text, count(*), count({table}.reserved_amount), sum({table}.reserved_amount)::text,"
    " array_agg({table}.budget_month_id ORDER BY r.id)"
    " FROM requests r {join} JOIN request_attempts a ON a.request_id = r.id GROUP BY 1 ORDER BY 1"
)


def _change(statement):
    _run(lambda conn: conn.execute(text(statement)))


@pytest.mark.parametrize(
    ("change", "undo", "homeless"),
    [
        ("SELECT 1", "SELECT 1", r"\[4\]"),  # request 4 of the old database has two tries
        (
            "UPDATE requests SET budget_month_id = 1 WHERE id = 1",  # a refused one, without a try
            "UPDATE requests SET budget_month_id = NULL WHERE id = 1",
            r"\[1, 4\]",
        ),
    ],
)
def test_0021_money_without_exactly_one_try_stops_it_and_changes_nothing(after_0020, change, undo, homeless):
    _change(change)
    try:
        before = _run(_whole_database)
        with pytest.raises(RuntimeError, match=f"hold money but don't have exactly one try: {homeless}"):
            _migrate(STEP_0021)
        assert _run(_whole_database) == before
    finally:
        _change(undo)


@pytest.fixture(scope="module")
def after_0021(after_0020):
    """The filled database after the step. Gives the rows of every table before it, the requests, the attempts, and
    the money of the requests by their status."""
    # The gateway never made a second try before this step. And one try from before there were budgets.
    _change("DELETE FROM request_attempts WHERE id = 8")
    _change("INSERT INTO requests (request_code, prompt, status) VALUES ('before_budgets', 'Hi', 'done')")
    _change("INSERT INTO request_attempts (request_id, ai_provider_id) SELECT max(id), 2 FROM requests")
    before = (
        _run(_rows_of_every_table),
        _run(lambda conn: _query(conn, REQUESTS_AS_BEFORE)),
        _run(lambda conn: _query(conn, ATTEMPTS_AS_BEFORE)),
        _run(lambda conn: _query(conn, MONEY_BY_STATUS.format(table="r", join="LEFT"))),
    )
    _migrate(STEP_0021)
    return before


async def test_0021_every_amount_is_on_its_requests_try_and_the_sums_are_the_same(after_0021, conn):
    assert after_0021[3] == [
        ("done", 2, 1, "0.5", [1, None]),
        ("failed", 1, 1, "0.25", [2]),
        ("refused", 1, 0, None, [None]),
        ("started", 1, 1, "0.1", [6]),
    ]
    assert await _query(conn, MONEY_BY_STATUS.format(table="a", join="LEFT")) == after_0021[3]


async def test_0021_everything_else_of_requests_and_attempts_stays(after_0021, conn):
    assert (len(after_0021[1]), len(after_0021[2])) == (5, 4)
    assert await _query(conn, REQUESTS_AS_BEFORE) == after_0021[1]
    assert await _query(conn, ATTEMPTS_AS_BEFORE) == after_0021[2]
    now, before = await _rows_of_every_table(conn), after_0021[0]
    others = before.keys() - {"requests", "request_attempts", "alembic_version"}
    assert now.keys() == before.keys()
    assert {table: now[table] for table in others} == {table: before[table] for table in others}


async def test_0021_the_columns_are_in_the_picked_order(after_0021, conn):
    for table, columns in {
        "requests": ["id", "gateway_key_id", "request_code", "prompt", "reply", "replied_at", "status", "status_reason"],
        "request_attempts": [
            "id", "request_id", "ai_provider_id", "budget_month_id", "model_name", "input_tokens", "output_tokens",
            "input_price_per_million", "output_price_per_million", "reserved_amount", "real_cost", "demo_cost",
            "failure_kind", "error_message", "ended_at", "is_failed",
        ],
    }.items():
        rows = await conn.execute(text(f"SELECT * FROM {table}"))
        assert list(rows.keys()) == [*columns, "created_at", "modified_at"]


# Before the refusals below: a refused row uses up an id too.
async def test_0021_new_rows_get_the_next_ids(after_0021, conn):
    new_request = "INSERT INTO requests (request_code, prompt, status) VALUES ('new', '', 'started') RETURNING id"
    [(request_id,)] = await _query(conn, new_request)
    assert request_id == await conn.scalar(text("SELECT max(id) FROM requests WHERE request_code <> 'new'")) + 1
    highest = await conn.scalar(text("SELECT max(id) FROM request_attempts"))
    new_attempt = f"INSERT INTO request_attempts (request_id, ai_provider_id) VALUES ({request_id}, 1) RETURNING id"
    assert await _query(conn, new_attempt) == [(highest + 1,)]


@pytest.mark.parametrize(
    ("change", "rule"),
    [
        ("UPDATE requests SET request_code = 'cafe_20261221_090000_dddd' WHERE id = 1", "one_request_per_code"),
        ("UPDATE requests SET gateway_key_id = 3 WHERE id = 1", "requests_gateway_key_id_fkey"),
        ("UPDATE requests SET status = 'Done'", "request_status"),
        ("UPDATE request_attempts SET budget_month_id = 3", "request_attempts_budget_month_id_fkey"),
        ("UPDATE request_attempts SET ai_provider_id = 4", "request_attempts_ai_provider_id_fkey"),
        ("DELETE FROM budget_months WHERE id = 1", "request_attempts_budget_month_id_fkey"),
        ("DELETE FROM requests WHERE id = 2", "request_attempts_request_id_fkey"),
    ],
)
async def test_0021_each_rule_still_refuses(after_0021, conn, change, rule):
    with pytest.raises(DBAPIError, match=rule):
        await conn.execute(text(change))


# --- Task 78: the table request_checks ---

STEP_0022 = "0022_request_checks"
NEW_CHECK = "INSERT INTO request_checks (request_id, name, ended_at, is_passed) VALUES (1, 'key', now(), true)"


@pytest.fixture(scope="module")
def after_0022(after_0021):
    """The filled database after the step. Gives the rows of every table before it."""
    before = _run(_rows_of_every_table)
    _migrate(STEP_0022)
    return before


async def test_0022_old_requests_have_no_checks_and_every_row_stays(after_0022, conn):
    now = await _rows_of_every_table(conn)
    assert now.pop("request_checks") == []
    del now["alembic_version"], after_0022["alembic_version"]
    assert now == after_0022


async def test_0022_the_columns_are_in_the_picked_order(after_0022, conn):
    rows = await conn.execute(text("SELECT * FROM request_checks"))
    assert list(rows.keys()) == [
        "id", "request_id", "request_attempt_id", "name", "ended_at", "is_passed", "created_at", "modified_at",
    ]


async def test_0022_checks_are_looked_up_by_their_request_and_by_their_try(after_0022, conn):
    """Without the second, deleting tries reads every check for each of them."""
    names = "SELECT indexname FROM pg_indexes WHERE tablename = 'request_checks' ORDER BY 1"
    assert await _query(conn, names) == [
        ("request_checks_pkey",), ("request_checks_request",), ("request_checks_request_attempt",),
    ]


async def test_0022_a_new_check_gets_its_id_and_dates(after_0022, conn):
    assert await _query(conn, f"{NEW_CHECK} RETURNING id, request_attempt_id, modified_at = created_at") == [
        (1, None, True)
    ]


@pytest.mark.parametrize(
    ("change", "rule"),
    [
        (NEW_CHECK.replace("'key'", "'budget'"), "request_check_name"),
        (NEW_CHECK.replace("(1,", "(999,"), "request_checks_request_id_fkey"),
        ("UPDATE request_checks SET request_attempt_id = 999", "request_checks_request_attempt_id_fkey"),
        (NEW_CHECK.replace("now()", "NULL"), "ended_at"),
    ],
)
async def test_0022_each_rule_refuses(after_0022, conn, change, rule):
    await conn.execute(text(NEW_CHECK))
    with pytest.raises(DBAPIError, match=rule):
        await conn.execute(text(change))


# --- Task 111: apps.default_model_name ---

STEP_0023 = "0023_default_model"


def test_0023_something_that_still_hangs_on_the_old_table_stops_it_and_changes_nothing(after_0022):
    _check_that_a_view_on_an_old_table_stops_it("apps", STEP_0023)


@pytest.fixture(scope="module")
def after_0023(after_0022):
    """The filled database after the step. Gives the rows of every table before it, and the apps with their values."""
    before = _run(_rows_of_every_table), _run(lambda conn: _query(conn, "SELECT * FROM apps ORDER BY id"))
    _migrate(STEP_0023)
    return before


async def test_0023_every_app_keeps_its_values_and_dates_and_gets_luna(after_0023, conn):
    apps = await _query(conn, "SELECT * FROM apps ORDER BY id")

    assert apps and apps == [(*row[:5], "gpt-6-luna", *row[5:]) for row in after_0023[1]]


async def test_0023_the_default_stands_with_the_apps_own_columns(after_0023, conn):
    rows = await conn.execute(text("SELECT * FROM apps"))
    assert list(rows.keys()) == [
        "id", "name", "max_requests_per_minute", "max_tokens_per_minute", "max_running_requests",
        "default_model_name", "is_deleted", "created_at", "modified_at",
    ]


async def test_0023_the_other_tables_keep_every_row_and_point_at_the_new_one(after_0023, conn):
    now = await _rows_of_every_table(conn)
    others = after_0023[0].keys() - {"apps", "alembic_version"}
    assert {table: now[table] for table in others} == {table: after_0023[0][table] for table in others}
    links = await _query(
        conn,
        "SELECT conrelid::regclass::text FROM pg_constraint WHERE confrelid = 'apps'::regclass ORDER BY 1",
    )
    assert links == [("app_developers",), ("audit_records",), ("budgets",), ("gateway_keys",)]


async def test_0023_a_new_app_gets_the_next_id_and_the_defaults(after_0023, conn):
    new = (await conn.execute(text("INSERT INTO apps (name) VALUES ('Newer') RETURNING *"))).one()

    assert new.id == max(row[0] for row in after_0023[1]) + 1
    assert new.default_model_name == "gpt-6-luna"


@pytest.mark.parametrize(
    ("change", "rule"),
    [
        ("UPDATE apps SET default_model_name = NULL", "default_model_name"),
        ("INSERT INTO apps (name) VALUES ('survey-chat')", "one_app_per_simple_name"),
        ("INSERT INTO apps (name) VALUES ('!?')", "app_name_allowed"),
        ("UPDATE apps SET max_running_requests = 0", "app_limits_above_zero"),
        ("DELETE FROM apps WHERE id = 2", "violates foreign key constraint"),
    ],
)
async def test_0023_each_rule_still_refuses(after_0023, conn, change, rule):
    with pytest.raises(IntegrityError, match=rule):
        await conn.execute(text(change))
