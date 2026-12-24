"""Task 49: an admin adds a developer to an app, and changes a developer's email."""
import asyncio

import pytest
from sqlalchemy import text

from tests.helpers import AUDIT, query_rows, refusal_of, run_sql, running_gateway, sign_up, viewer_of, wait_for_blocked

SAM = {"id": 1, "name": "Sam", "email": "sam@example.com"}
LEA = {"id": 2, "name": "Lea", "email": "lea@example.com"}
EMAIL_TAKEN = {"error": {"type": "already_taken", "message": "another developer has this email"}}


@pytest.fixture
async def admin(engine):
    """Raj's browser. He's the admin. Sam is on the app "Pilot" (1), and nobody on "Rocket" (2)."""
    async with running_gateway() as running:
        await sign_up(running)
        await run_sql(engine, "INSERT INTO apps (name) VALUES ('Pilot'), ('Rocket')")
        await _add(running, "Sam", "sam@example.com")
        yield running


async def _add(browser, name, email, app_id=1):
    return await browser.post(f"/api/apps/{app_id}/developers", json={"name": name, "email": email})


async def _email(browser, email, developer_id=1):
    return await browser.post(f"/api/developers/{developer_id}/email", json={"email": email})


async def _developers(engine):
    return await query_rows(engine, "SELECT name, email FROM developers ORDER BY id")


async def _links(engine):
    return await query_rows(engine, "SELECT app_id, developer_id FROM app_developers ORDER BY 1, 2")


async def _records(engine):
    """What happened after the fixture added Sam."""
    return await query_rows(
        engine,
        f"SELECT done_by, action, app_id, developer, email, old_value, new_value FROM {AUDIT}"
        " WHERE id > 1 ORDER BY id",
    )


# --- Add a developer ---


async def test_a_new_developer_is_listed_and_audited_as_typed(admin, engine):
    answer = await _add(admin, "Lea", "Lea@Example.com")
    lea = LEA | {"email": "Lea@Example.com"}
    assert (answer.status_code, answer.json()) == (200, {"developers": [lea, SAM]})  # by name
    assert await _records(engine) == [("Raj", "developer_added", 1, "Lea", "Lea@Example.com", None, None)]


async def test_the_same_email_on_a_second_app_is_the_same_developer(admin, engine):
    answer = await _add(admin, "Sam", "SAM@example.com", app_id=2)
    assert answer.json() == {"developers": [SAM]}  # the saved spelling stays
    assert await _developers(engine) == [("Sam", "sam@example.com")]
    assert await _links(engine) == [(1, 1), (2, 1)]
    assert await _records(engine) == [("Raj", "developer_added", 2, "Sam", "sam@example.com", None, None)]


async def test_another_name_with_a_known_email_changes_the_name(admin, engine):
    answer = await _add(admin, "Samuel", "sam@example.com", app_id=2)
    assert answer.json() == {"developers": [SAM | {"name": "Samuel"}]}
    assert await _developers(engine) == [("Samuel", "sam@example.com")]
    assert await _records(engine) == [
        ("Raj", "developer_name_changed", None, "Samuel", "sam@example.com", "Sam", "Samuel"),
        ("Raj", "developer_added", 2, "Samuel", "sam@example.com", None, None),
    ]


async def test_someone_already_on_the_app_is_refused_and_nothing_changes(admin, engine):
    answer = await _add(admin, "Samuel", "SAM@example.com")
    assert refusal_of(answer) == (409, "already_taken", "Sam is already on this app")
    assert await _developers(engine) == [("Sam", "sam@example.com")]
    assert await _links(engine) == [(1, 1)]
    assert await _records(engine) == []


async def test_an_email_someone_is_just_changing_to_is_still_found_on_the_app(admin, engine):
    async with engine.connect() as other, engine.connect() as watcher:
        await other.execute(text("UPDATE developers SET email = 'new@example.com'"))
        request = asyncio.create_task(_add(admin, "Sam", "new@example.com"))
        await wait_for_blocked(watcher, [request])
        await other.commit()
        answer = await request
    assert refusal_of(answer) == (409, "already_taken", "Sam is already on this app")


@pytest.mark.parametrize(
    ("name", "email", "message"),
    [("  ", "lea@example.com", "name needed"), ("Lea", "", "email needed")],
)
async def test_a_developer_needs_a_name_and_an_email(admin, engine, name, email, message):
    assert refusal_of(await _add(admin, name, email)) == (400, "bad_request", message)
    assert await _developers(engine) == [("Sam", "sam@example.com")]


@pytest.mark.parametrize(
    ("address", "body"),
    [
        ("/api/apps/2/developers", {"name": "Lea", "email": "lea@example"}),
        ("/api/developers/1/email", {"email": "sam@example"}),
    ],
)
async def test_an_email_that_is_not_one_is_refused_and_nothing_changes(admin, engine, address, body):
    answer = await admin.post(address, json=body)
    assert refusal_of(answer) == (400, "bad_request", "email: must look like name@company.com")
    assert await _developers(engine) == [("Sam", "sam@example.com")]
    assert await _links(engine) == [(1, 1)]
    assert await _records(engine) == []


async def test_an_unknown_app_is_refused(admin, engine):
    assert refusal_of(await _add(admin, "Lea", "lea@example.com", app_id=9)) == (
        404, "not_found", "There is no such app",
    )
    assert await _developers(engine) == [("Sam", "sam@example.com")]


# --- Change an email ---


async def test_a_changed_email_shows_on_every_app(admin, engine):
    await _add(admin, "Sam", "sam@example.com", app_id=2)
    answer = await _email(admin, "new@example.com")
    assert (answer.status_code, answer.json()) == (200, SAM | {"email": "new@example.com"})
    assert await query_rows(
        engine,
        "SELECT app_id, email FROM app_developers JOIN developers d ON d.id = developer_id ORDER BY app_id",
    ) == [(1, "new@example.com"), (2, "new@example.com")]
    assert (await _records(engine))[1:] == [
        ("Raj", "developer_email_changed", None, "Sam", "new@example.com", "sam@example.com", "new@example.com")
    ]


async def test_only_the_capitals_of_an_email_can_be_changed(admin, engine):
    assert (await _email(admin, "Sam@Example.com")).status_code == 200
    assert await _developers(engine) == [("Sam", "Sam@Example.com")]
    assert len(await _records(engine)) == 1


async def test_the_same_email_again_changes_nothing(admin, engine):
    answer = await _email(admin, "sam@example.com")
    assert (answer.status_code, answer.json()) == (200, SAM)
    assert await _records(engine) == []


async def test_another_developers_email_is_refused(admin, engine):
    await _add(admin, "Lea", "lea@example.com")
    answer = await _email(admin, "LEA@example.com")
    assert (answer.status_code, answer.json()) == (409, EMAIL_TAKEN)
    assert await _developers(engine) == [("Sam", "sam@example.com"), ("Lea", "lea@example.com")]
    assert len(await _records(engine)) == 1  # only that Lea was added


async def test_the_email_of_a_developer_on_no_app_is_refused(admin, engine):
    await run_sql(engine, "INSERT INTO developers (name, email) VALUES ('Lea', 'lea@example.com')")
    answer = await _email(admin, "lea@example.com")
    assert (answer.status_code, answer.json()) == (409, EMAIL_TAKEN)
    assert await _developers(engine) == [("Sam", "sam@example.com"), ("Lea", "lea@example.com")]


async def test_of_two_developers_taking_one_email_at_once_one_gets_it(admin, engine):
    await _add(admin, "Lea", "lea@example.com")
    async with engine.connect() as other, engine.connect() as watcher:
        # Lea's change is saved but isn't finished.
        await other.execute(text("UPDATE developers SET email = 'new@example.com' WHERE id = 2"))
        request = asyncio.create_task(_email(admin, "NEW@example.com"))
        await wait_for_blocked(watcher, [request])
        await other.commit()
        answer = await request
    assert (answer.status_code, answer.json()) == (409, EMAIL_TAKEN)


async def test_an_unknown_developer_and_an_empty_email_are_refused(admin, engine):
    answer = await _email(admin, "new@example.com", developer_id=9)
    assert refusal_of(answer) == (404, "not_found", "There is no such developer")
    assert refusal_of(await _email(admin, " ")) == (400, "bad_request", "email needed")
    assert await _developers(engine) == [("Sam", "sam@example.com")]


@pytest.mark.parametrize(
    ("address", "body"),
    [
        ("/api/apps/2/developers", {"name": "Lea", "email": "lea@example.com"}),
        ("/api/developers/1/email", {"email": "new@example.com"}),
    ],
)
async def test_a_viewer_is_refused(admin, engine, address, body):
    async with viewer_of(admin, engine) as viewer:
        answer = await viewer.post(address, json=body)
    assert (answer.status_code, answer.json()["error"]["type"]) == (403, "not_allowed")
    assert await _developers(engine) == [("Sam", "sam@example.com")]
    assert await _links(engine) == [(1, 1)]
