"""Dummy data (task 130): added and removed again, without touching the user's own rows."""
import asyncio
import os
from pathlib import Path
import sys

import pytest
from sqlalchemy.exc import IntegrityError

from app.models import Base
from scripts.dummy_data import DummyError, add_dummies, remove_dummies
from scripts.seed import seed
from tests.conftest import TEST_DATABASE_URL
from tests.helpers import (
    PASSWORD,
    make_settings,
    query_rows,
    run_sql,
    running_gateway,
    send,
    set_person,
    sign_up,
    write_settings_file,
)

DUMMY_PASSWORD = "dummy test password"
FEW = {"apps": 25, "people": 40, "busy_apps": 8, "requests": 200}
FIRST_DUMMY_APP = "Invoice helper (dummy 0001)"
DUMMY_ADMIN = "raj.iyer-d0001"


async def add(engine, **numbers):
    await add_dummies(engine, make_settings(), DUMMY_PASSWORD, **FEW | numbers)


async def everything(engine):
    """Every row of every table."""
    return {table: await query_rows(engine, f"SELECT * FROM {table} ORDER BY id") for table in Base.metadata.tables}


@pytest.fixture
async def own_data(engine, key_secret):
    """The user's own admin, app and request, and things that look a bit like dummies."""
    async with running_gateway() as client:
        assert (await sign_up(client)).status_code == 200
        key = await seed(engine, "Survey chat")
        assert (await send(client, key)).status_code == 200
    await seed(engine, "Load test (dummy)")
    await seed(engine, "Invoices (dummy 12)")
    for username, email in (("maria.lopez-d0001x", "maria.lopez-d0001x@example.com"), ("li.wu-d0002", "li@veridian.com")):
        await run_sql(
            engine,
            "INSERT INTO dashboard_users (username, email, password_hash, role, status)"
            " VALUES (:username, :email, 'x', 'viewer', 'approved')",
            username=username,
            email=email,
        )
    await run_sql(engine, "INSERT INTO developers (name, email) VALUES ('Own', 'own.dev-d0001@veridian.com')")
    return await everything(engine)


async def test_add_then_remove_leaves_every_table_as_it_was(engine, own_data):
    await add(engine)
    added = await everything(engine)
    assert len(added["apps"]) == len(own_data["apps"]) + FEW["apps"]
    assert len(added["dashboard_users"]) == len(own_data["dashboard_users"]) + FEW["people"]
    assert len(added["requests"]) == len(own_data["requests"]) + FEW["requests"]
    assert added["audit_records"] == own_data["audit_records"]

    removed, stayed = await remove_dummies(engine)
    assert stayed == []
    assert removed["apps"] == FEW["apps"]
    assert await everything(engine) == own_data


async def test_the_data_follows_the_apps_own_rules(engine, own_data):
    await add(engine)
    # Each month spent exactly what its attempts cost, and carried over what the month before had left.
    assert await query_rows(
        engine,
        "SELECT m.id FROM budget_months m LEFT JOIN requests r ON r.budget_month_id = m.id"
        " LEFT JOIN request_attempts a ON a.request_id = r.id"
        " GROUP BY m.id HAVING m.spent_amount <> coalesce(sum(a.real_cost), 0) OR m.reserved_amount <> 0",
    ) == []
    assert await query_rows(
        engine,
        "SELECT * FROM (SELECT carried_over_amount AS carried, lag(carried_over_amount + added_amount - spent_amount)"
        " OVER (PARTITION BY budget_id ORDER BY month_starts_on) AS had FROM budget_months) m WHERE carried <> had",
    ) == []
    # Every budget has its current month, so no top-up is waiting.
    assert await query_rows(
        engine,
        "SELECT budget_id FROM budget_months GROUP BY budget_id"
        " HAVING max(month_starts_on) + interval '1 month' <= current_date",
    ) == []
    # A refused request has no attempt and no budget, every other one has both. Nothing is out of order.
    assert await query_rows(
        engine,
        "SELECT r.status, count(*) FILTER (WHERE a.id IS NULL), count(a.id), count(r.budget_month_id) FROM requests r"
        " LEFT JOIN request_attempts a ON a.request_id = r.id WHERE r.request_code ~ '_d[0-9]+$'"
        " GROUP BY r.status ORDER BY r.status::text",
    ) == [("done", 0, 170, 170), ("failed", 0, 10, 10), ("refused", 20, 0, 0)]
    assert await query_rows(
        engine,
        "SELECT r.id FROM requests r JOIN gateway_keys k ON k.id = r.gateway_key_id JOIN apps a ON a.id = k.app_id"
        " WHERE r.request_code ~ '_d[0-9]+$' AND NOT (a.created_at < k.created_at AND k.created_at < r.created_at AND r.created_at < now()"
        " AND r.created_at > now() - interval '31 days')",
    ) == []
    # Every role and status.
    assert len(await query_rows(engine, "SELECT DISTINCT role, status FROM dashboard_users")) == 5


async def test_dummies_work_on_the_pages_without_audit_entries(engine, own_data):
    await add(engine, people=1200)  # 60 blocked, so their list has a second page
    async with running_gateway() as client:
        login = {"username": DUMMY_ADMIN, "password": DUMMY_PASSWORD}
        assert (await client.post("/api/login", json=login)).status_code == 200
        blocked = (await client.get("/api/people")).json()["blocked"]
        assert blocked["total"] == 60 and blocked["more"]
        assert blocked["people"][0]["blocked_by"] is None
        after = blocked["people"][-1]["username"]
        rest = (await client.get("/api/people/more", params={"list": "blocked", "after": after})).json()
        assert len({person["username"] for person in blocked["people"] + rest["people"]}) == 60

        # The first app's key was replaced, and nobody is named for it.
        app_id = (await query_rows(engine, f"SELECT id FROM apps WHERE name = '{FIRST_DUMMY_APP}'"))[0][0]
        page = await client.get(f"/api/apps/{app_id}")
        assert page.status_code == 200
        assert page.json()["cancelled_keys"][0]["cancelled_by"] is None
        for address in ("/api/apps", "/api/requests", "/api/audit", "/api/usage", "/api/live-map"):
            assert (await client.get(address)).status_code == 200, address

        # A dummy's key is found by its fingerprint and works.
        key = (await client.post(f"/api/apps/{app_id}/key/show")).json()["key"]
        assert (await send(client, key)).status_code == 200


async def test_a_dummy_that_something_points_at_stays(engine, own_data):
    await add(engine)
    other_app = "Survey summaries (dummy 0002)"
    async with running_gateway() as client:
        # A dummy admin changes an app, and an admin looks at another app's key.
        await client.post("/api/login", json={"username": DUMMY_ADMIN, "password": DUMMY_PASSWORD})
        app_id = (await query_rows(engine, f"SELECT id FROM apps WHERE name = '{FIRST_DUMMY_APP}'"))[0][0]
        assert (await client.post(f"/api/apps/{app_id}/key/show")).status_code == 200
        # A real request with a third app's key.
        await client.post("/api/login", json={"username": "Raj", "password": PASSWORD})
        third = (await query_rows(engine, "SELECT id FROM apps WHERE name ~ 'dummy 0003'"))[0][0]
        key = (await client.post(f"/api/apps/{third}/key/show")).json()["key"]
        await run_sql(engine, "ALTER TABLE audit_records DISABLE TRIGGER USER")
        await run_sql(engine, f"DELETE FROM audit_records WHERE app_id = {third}")
        await run_sql(engine, "ALTER TABLE audit_records ENABLE TRIGGER USER")
        assert (await send(client, key)).status_code == 200
    # An app of the user's has a dummy developer.
    await run_sql(
        engine,
        "INSERT INTO app_developers (app_id, developer_id) SELECT a.id, d.id FROM apps a, developers d"
        " WHERE a.name = 'Survey chat' AND d.email ~ '-d0004@example.com'",
    )

    _, stayed = await remove_dummies(engine)

    third_app = (await query_rows(engine, f"SELECT name FROM apps WHERE id = {third}"))[0][0]
    assert f"app {FIRST_DUMMY_APP}" in stayed and f"app {third_app}" in stayed and f"app {other_app}" not in stayed
    assert [line for line in stayed if line.startswith("person")] == [f"person {DUMMY_ADMIN}"]
    assert len([line for line in stayed if line.startswith("developer")]) == 3
    assert await query_rows(engine, f"SELECT role, status FROM dashboard_users WHERE username = '{DUMMY_ADMIN}'") == [
        ("viewer", "removed")
    ]
    assert await query_rows(
        engine, "SELECT 1 FROM logins l JOIN dashboard_users u ON u.id = l.dashboard_user_id WHERE u.username ~ '-d'"
    ) == []
    assert len(await query_rows(engine, "SELECT 1 FROM apps")) == len(own_data["apps"]) + 2

    # What stayed doesn't stop the next add, which takes other numbers.
    await add(engine)
    assert len(await query_rows(engine, "SELECT 1 FROM apps")) == len(own_data["apps"]) + 2 + FEW["apps"]


@pytest.mark.parametrize("password", [None, "", "short"])
async def test_nothing_is_added_without_a_password(engine, own_data, password):
    with pytest.raises(DummyError, match="DUMMY_PASSWORD"):
        await add_dummies(engine, make_settings(), password, **FEW)
    assert await everything(engine) == own_data


async def test_adding_twice_is_refused(engine, own_data):
    await add(engine)
    added = await everything(engine)
    with pytest.raises(DummyError, match="there already"):
        await add(engine)
    assert await everything(engine) == added


async def test_without_an_own_admin_nothing_is_added_or_removed(engine, own_data):
    await add(engine)
    added = await everything(engine)
    await set_person(engine, "Raj", "role", "viewer")
    with pytest.raises(DummyError, match="nothing was removed"):
        await remove_dummies(engine)
    assert (await everything(engine))["apps"] == added["apps"]
    await set_person(engine, "Raj", "role", "admin")
    await remove_dummies(engine)
    await set_person(engine, "Raj", "status", "removed")
    with pytest.raises(DummyError, match="Sign up first"):
        await add(engine)


async def test_a_failure_halfway_leaves_nothing(engine, own_data):
    # The user's own app has the name the last dummy would get.
    await seed(engine, "Contract reader (dummy 0004) x")
    await run_sql(engine, "UPDATE apps SET name = 'contract-reader dummy 0004' WHERE name ~ 'dummy 0004'")
    before = await everything(engine)
    with pytest.raises(IntegrityError):
        await add(engine)
    assert await everything(engine) == before


async def test_the_command_names_the_database_and_no_password(engine, tmp_path, own_data):
    env = os.environ | {
        "SETTINGS_FILE": str(write_settings_file(tmp_path, database_url=TEST_DATABASE_URL)),
        "DUMMY_PASSWORD": "",
    }
    run = await asyncio.create_subprocess_exec(
        sys.executable, "-m", "scripts.dummy_data", "add",
        cwd=Path(__file__).parents[1], env=env, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
    )
    printed, complaint = await run.communicate()
    assert run.returncode == 1
    assert printed.decode().startswith(f"Database: {TEST_DATABASE_URL.split('@')[0]}")
    assert "Set DUMMY_PASSWORD" in complaint.decode()
    assert await everything(engine) == own_data
