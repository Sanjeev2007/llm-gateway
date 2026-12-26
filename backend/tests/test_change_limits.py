"""Task 77: an admin changes an app's limits."""
import pytest

from tests.helpers import at_once, query_rows, refusal_of, running_gateway, sign_up, viewer_of

SAVED = "SELECT max_requests_per_minute, max_tokens_per_minute, max_running_requests FROM apps"
RECORDS = "SELECT action, app_id, old_value, new_value FROM audit_records ORDER BY id"


@pytest.fixture
async def admin(engine, app_key):
    """Raj's browser. He's the admin. There's one app, with the database's limits: 60, 60,000 and 5."""
    async with running_gateway() as running:
        await sign_up(running)
        yield running


async def _set(browser, app_id=1, **limits):
    return await browser.post(f"/api/apps/{app_id}/limits", json=limits)


async def test_a_changed_limit_is_saved_and_shown_with_one_record(admin, engine):
    answer = await _set(admin, requests_per_minute=30)

    now = {"requests_per_minute": 30, "tokens_per_minute": 60000, "max_running": 5}
    assert (answer.status_code, answer.json()) == (200, now)
    assert (await admin.get("/api/apps/1")).json()["limits"] == now
    assert await query_rows(engine, SAVED) == [(30, 60000, 5)]
    assert await query_rows(engine, RECORDS) == [
        ("limit_changed", 1, "60 requests a minute", "30 requests a minute")
    ]
    record = (await admin.get("/api/audit")).json()["records"][0]
    assert (record["who"], record["what"]) == ("Raj", "Survey chat's limit")


async def test_each_value_that_changed_gets_its_own_record(admin, engine):
    await _set(admin, requests_per_minute=1, tokens_per_minute=1, max_running=1)

    assert await query_rows(engine, RECORDS) == [
        ("limit_changed", 1, "60 requests a minute", "1 request a minute"),
        ("limit_changed", 1, "60,000 tokens a minute", "1 token a minute"),
        ("limit_changed", 1, "5 running at once", "1 running at once"),
    ]


async def test_the_same_value_again_makes_no_record(admin, engine):
    answer = await _set(admin, requests_per_minute=60, max_running=5)

    assert answer.status_code == 200
    assert await query_rows(engine, RECORDS) == []


async def test_an_old_page_does_not_undo_another_change(admin, engine):
    await _set(admin, requests_per_minute=30)
    await _set(admin, max_running=2)

    assert await query_rows(engine, SAVED) == [(30, 60000, 2)]


async def test_two_admins_at_once_are_recorded_one_after_the_other(admin, engine):
    await at_once(
        engine,
        "SELECT 1 FROM apps FOR UPDATE",
        _set(admin, requests_per_minute=30),
        _set(admin, requests_per_minute=90),
    )

    records = await query_rows(engine, RECORDS)
    # The second one's "from" is what the first one saved.
    assert records[1][2] == records[0][3]


async def test_the_largest_number_the_database_holds_is_taken(admin, engine):
    assert (await _set(admin, tokens_per_minute=2**31 - 1)).status_code == 200
    assert await query_rows(engine, SAVED) == [(60, 2**31 - 1, 5)]


@pytest.mark.parametrize("value", [0, -1, 1.5, 2**31, "many"])
async def test_what_is_not_a_limit_is_refused_and_nothing_is_saved(admin, engine, value):
    answer = await _set(admin, requests_per_minute=30, max_running=value)

    assert answer.status_code == 400
    assert await query_rows(engine, SAVED) == [(60, 60000, 5)]
    assert await query_rows(engine, RECORDS) == []


async def test_a_deleted_app_is_refused(admin, engine):
    await admin.post("/api/apps/1/delete")

    answer = await _set(admin, requests_per_minute=30)

    assert refusal_of(answer) == (409, "out_of_date", "This app was deleted")
    assert await query_rows(engine, SAVED) == [(60, 60000, 5)]


async def test_an_app_that_is_not_there_is_refused(admin):
    assert (await _set(admin, app_id=99, requests_per_minute=30)).status_code == 404


async def test_a_viewer_cannot_change_them(admin, engine):
    async with viewer_of(admin, engine) as viewer:
        answer = await _set(viewer, requests_per_minute=30)

    assert answer.status_code == 403
    assert await query_rows(engine, SAVED) == [(60, 60000, 5)]
