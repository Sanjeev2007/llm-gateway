"""Task 129: what only the gateway knows about a name or an email, asked while the admin types."""
import pytest

from tests.helpers import (
    AUDIT,
    add_named_app,
    another_browser,
    query_rows,
    refusal_of,
    run_sql,
    running_gateway,
    sign_up,
    viewer_of,
)

TAKEN = "app name already taken"
NAME = "/api/apps/check-name"


@pytest.fixture
async def admin(engine):
    """Raj's browser. He's the admin. "Survey chat" (1) and "Pilot" (2) are apps, Sam and Lea developers."""
    async with running_gateway() as running:
        await sign_up(running)
        await add_named_app(engine, "Survey chat")
        await add_named_app(engine, "Pilot")
        await run_sql(
            engine,
            "INSERT INTO developers (name, email) VALUES ('Sam', 'sam@example.com'), ('Lea', 'lea@example.com')",
        )
        yield running


async def _name(browser, name, app_id=None):
    answer = await browser.post(NAME, json={"name": name, "app_id": app_id})
    assert answer.status_code == 200
    return answer.json()["problem"]


async def _email(browser, email, developer_id=1):
    return await browser.post(f"/api/developers/{developer_id}/check-email", json={"email": email})


@pytest.mark.parametrize(
    "name, problem",
    [
        ("Rocket", None),
        ("Survey chat", TAKEN),
        (" survey-CHAT! ", TAKEN),
        ("invalid", TAKEN),
        ("!!", "an app name needs at least one letter or number"),
    ],
)
async def test_what_a_new_app_is_told_about_a_name(admin, name, problem):
    assert await _name(admin, name) == problem


async def test_a_deleted_apps_name_stays_taken(admin):
    assert (await admin.post("/api/apps/2/delete")).status_code == 204

    assert await _name(admin, "pilot") == TAKEN
    assert await _name(admin, "pilot", app_id=1) == TAKEN


async def test_an_old_name_is_taken_for_others_and_free_for_its_own_app(admin):
    assert (await admin.post("/api/apps/1/rename", json={"name": "Rocket"})).status_code == 200

    assert await _name(admin, "survey-chat") == TAKEN
    assert await _name(admin, "Survey chat", app_id=2) == TAKEN
    assert await _name(admin, "Survey chat", app_id=1) is None
    assert await _name(admin, "ROCKET", app_id=1) is None


async def test_asking_saves_nothing_and_writes_no_audit_record(admin, engine):
    everything = f"SELECT * FROM {AUDIT}"
    before = await query_rows(engine, everything)

    await _name(admin, "Rocket", app_id=1)
    await _name(admin, "Pilot")
    await _email(admin, "new@example.com")

    assert await query_rows(engine, everything) == before
    assert await query_rows(engine, "SELECT name FROM apps ORDER BY id") == [("Survey chat",), ("Pilot",)]
    assert await query_rows(engine, "SELECT email FROM developers WHERE id = 1") == [("sam@example.com",)]


@pytest.mark.parametrize(
    "email, problem",
    [
        ("new@example.com", None),
        ("Sam@Example.com", None),  # their own
        ("LEA@example.com", "another developer has this email"),
    ],
)
async def test_what_a_developer_is_told_about_an_email(admin, email, problem):
    answer = await _email(admin, email)

    assert (answer.status_code, answer.json()) == (200, {"problem": problem})


async def test_an_unknown_developer_is_refused(admin):
    assert refusal_of(await _email(admin, "new@example.com", developer_id=99)) == (
        404,
        "not_found",
        "There is no such developer",
    )


async def test_only_an_admin_may_ask(admin, engine):
    async with viewer_of(admin, engine) as viewer:
        for answer in [await viewer.post(NAME, json={"name": "Pilot"}), await _email(viewer, "lea@example.com")]:
            assert refusal_of(answer)[:2] == (403, "not_allowed")
    async with another_browser(admin) as stranger:
        for answer in [await stranger.post(NAME, json={"name": "Pilot"}), await _email(stranger, "lea@example.com")]:
            assert refusal_of(answer)[:2] == (401, "not_logged_in")
