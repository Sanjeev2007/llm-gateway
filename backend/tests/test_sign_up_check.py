"""Task 129: a taken username or email, asked about while someone signs up, without a login."""
import pytest

from tests.helpers import another_browser, query_rows, refusal_of, running_gateway, set_person, sign_up

CHECK = "/api/sign-up/check"
TAKEN = "already taken"
BLOCKED = "This username or email is blocked"


@pytest.fixture
async def stranger(engine):
    """A browser nobody is logged in on. Raj is the admin, Mia was rejected and Tom removed."""
    async with running_gateway() as running:
        for name in ("Raj", "Mia", "Tom"):
            await sign_up(running, name, f"{name.lower()}@example.com")
        await set_person(engine, "Mia", "status", "rejected")
        await set_person(engine, "Tom", "status", "removed")
        async with another_browser(running) as browser:
            yield browser


@pytest.mark.parametrize(
    ("box", "problem"),
    [
        ({"username": "Lea"}, None),
        ({"email": "lea@example.com"}, None),
        ({"username": "Raj"}, TAKEN),
        ({"username": " rAJ "}, TAKEN),
        ({"email": "RAJ@Example.com"}, TAKEN),
        ({"username": "mia"}, BLOCKED),
        ({"email": "MIA@example.com"}, BLOCKED),
        ({"username": "Tom"}, TAKEN),
        ({"email": "tom@example.com"}, TAKEN),
    ],
)
async def test_what_a_box_is_told_and_nothing_more(stranger, box, problem):
    answer = await stranger.post(CHECK, json=box)

    assert (answer.status_code, answer.json()) == (200, {"problem": problem})
    assert "set-cookie" not in answer.headers


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"username": None},
        {"username": "Raj", "email": "raj@example.com"},
        {"username": "  "},
        {"username": "R\u200baj"},
        {"email": "raj"},
    ],
)
async def test_anything_but_one_good_box_is_refused(stranger, body):
    assert refusal_of(await stranger.post(CHECK, json=body))[:2] == (400, "bad_request")


async def test_an_ended_logins_cookie_changes_nothing(stranger):
    stranger.cookies.set("login_8000", "no-such-login")

    answer = await stranger.post(CHECK, json={"username": "Raj"})

    assert (answer.status_code, answer.json()) == (200, {"problem": TAKEN})
    assert "set-cookie" not in answer.headers


async def test_asking_writes_nothing(stranger, engine):
    async def everything():
        tables = ("dashboard_users", "logins", "audit_records")
        return [await query_rows(engine, f"SELECT * FROM {table} ORDER BY id") for table in tables]

    before = await everything()
    await stranger.post(CHECK, json={"username": "Lea"})
    await stranger.post(CHECK, json={"email": "raj@example.com"})

    assert await everything() == before
