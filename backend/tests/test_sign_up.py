"""Task 28: the People table and sign-up."""
import asyncio
from collections import Counter

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from tests.helpers import PASSWORD, refusal_of, running_gateway, sign_up, wait_for_blocked

ALREADY_TAKEN = {"error": {"type": "already_taken", "message": "already taken"}}


@pytest.fixture
async def client(engine):
    async with running_gateway() as running:
        yield running


async def _people(engine):
    async with engine.connect() as conn:
        return (await conn.execute(text("SELECT * FROM dashboard_users ORDER BY created_at"))).mappings().all()


async def _sign_up_at_the_same_moment(client, engine, people):
    """Hold every sign-up at the people's table until all have got there, then let them go together."""
    async with engine.connect() as gate, engine.connect() as watcher:
        await gate.execute(text("LOCK TABLE dashboard_users IN ACCESS EXCLUSIVE MODE"))
        sign_ups = [asyncio.create_task(sign_up(client, **person)) for person in people]
        await wait_for_blocked(watcher, sign_ups)
        await gate.rollback()
        return await asyncio.gather(*sign_ups)


async def test_first_person_is_admin_and_the_next_ones_wait(client):
    answers = [await sign_up(client, name, f"{name}@example.com") for name in ("Raj", "Mia", "Tom")]
    assert [answer.status_code for answer in answers] == [200, 200, 200]
    assert [answer.json() for answer in answers] == [
        {"username": "Raj", "role": "admin", "status": "approved"},
        {"username": "Mia", "role": "viewer", "status": "waiting"},
        {"username": "Tom", "role": "viewer", "status": "waiting"},
    ]


@pytest.mark.parametrize(
    ("username", "email"),
    [("Raj", "other@example.com"), ("rAJ", "other@example.com"), (" raj ", "other@example.com"),
     ("Other", "raj@example.com"), ("Other", "RAJ@Example.com")],
)
async def test_used_username_or_email_is_already_taken(client, engine, username, email):
    await sign_up(client)
    answer = await sign_up(client, username, email)
    assert (answer.status_code, answer.json()) == (409, ALREADY_TAKEN)
    assert [person["username"] for person in await _people(engine)] == ["Raj"]


async def test_people_signing_up_first_at_the_same_moment_give_one_admin(client, engine):
    people = [{"username": f"p{n}", "email": f"p{n}@example.com"} for n in range(5)]
    answers = await _sign_up_at_the_same_moment(client, engine, people)
    assert Counter((a.json()["role"], a.json()["status"]) for a in answers) == {
        ("admin", "approved"): 1,
        ("viewer", "waiting"): 4,
    }


@pytest.mark.parametrize("same", ["username", "email"])
async def test_same_username_or_email_at_the_same_moment_is_taken_for_all_but_one(client, engine, same):
    people = [
        {"username": "Raj", "email": "raj@example.com"},
        {"username": "Mia", "email": "mia@example.com"} | {same: {"username": "raj", "email": "RAJ@example.com"}[same]},
    ]
    answers = await _sign_up_at_the_same_moment(client, engine, people)
    assert sorted(answer.status_code for answer in answers) == [200, 409]
    assert len(await _people(engine)) == 1


async def test_password_is_not_readable_in_the_database(client, engine):
    await sign_up(client)
    [person] = await _people(engine)
    assert PASSWORD not in str(dict(person))
    assert person["password_hash"].startswith("$argon2id$")


@pytest.mark.parametrize("field", ["username", "password", "email"])
@pytest.mark.parametrize("value", [None, "", "  ", 5])
async def test_missing_or_empty_field_is_a_bad_request(client, engine, field, value):
    body = {"username": "Raj", "password": PASSWORD, "email": "raj@example.com"} | {field: value}
    if value is None:
        del body[field]
    answer = await client.post("/api/sign-up", json=body)
    assert answer.status_code == 400
    assert answer.json()["error"].keys() == {"type", "message"}
    assert answer.json()["error"]["type"] == "bad_request"
    assert field in answer.json()["error"]["message"]
    assert await _people(engine) == []


async def test_failed_statement_does_not_show_its_values(engine):
    with pytest.raises(DBAPIError) as failure:
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1 / 0 WHERE :value <> ''"), {"value": "secret-hash"})
    assert "secret-hash" not in str(failure.value)


async def test_password_needs_8_characters_and_is_not_repeated(client):
    answer = await sign_up(client, password="s3cret7")
    assert answer.status_code == 400
    assert answer.json()["error"]["message"] == "password must be at least 8 characters"
    assert "s3cret7" not in answer.text
    assert (await sign_up(client, password="s3cret78")).status_code == 200


@pytest.mark.parametrize("field", ["username", "email"])
async def test_field_left_empty_is_said_to_be_needed(client, field):
    answer = await sign_up(client, **{field: "  "})
    assert (answer.status_code, answer.json()["error"]["message"]) == (400, f"{field} needed")


@pytest.mark.parametrize(
    "person", [{"username": "r" * 255}, {"email": "r" * 243 + "@example.com"}, {"email": "ra\x00j@example.com"}]
)
async def test_text_the_database_cannot_hold_is_a_bad_request(client, person):
    assert (await sign_up(client, **person)).status_code == 400


@pytest.mark.parametrize(
    "email",
    [
        "not-an-email", "raj@", "@example.com", "raj@example", "raj@example..com", "raj@.example.com",
        "raj@example.com.", "ra j@example.com", "raj@exam ple.com", "raj@@example.com", "a@b.com,c@d.com",
    ],
)
async def test_text_that_does_not_look_like_an_email_is_refused(client, engine, email):
    answer = await sign_up(client, email=email)
    assert refusal_of(answer) == (400, "bad_request", "email: must look like name@company.com")
    assert await _people(engine) == []


@pytest.mark.parametrize(
    "email",
    ["raj@example.com", "raj.k+gw@mail.example.co.in", "RAJ@Example.com", "ren\u00e9@soci\u00e9t\u00e9.fr",
     "  raj@example.com "],
)
async def test_email_is_accepted_and_saved_without_the_spaces_around_it(client, engine, email):
    assert (await sign_up(client, email=email)).status_code == 200
    assert [person["email"] for person in await _people(engine)] == [email.strip()]


@pytest.mark.parametrize("username", ["raj\u200b", "ra\x00j"])
async def test_username_with_an_invisible_character_is_a_bad_request(client, username):
    answer = await sign_up(client, username)
    assert answer.status_code == 400
    assert answer.json()["error"] == {
        "type": "bad_request",
        "message": "username: can't contain invisible characters",
    }


async def test_two_ways_of_writing_one_letter_are_one_username(client):
    assert (await sign_up(client, "\u00c9va")).status_code == 200  # É as one character
    answer = await sign_up(client, "e\u0301va", "other@example.com")  # e and an accent
    assert (answer.status_code, answer.json()) == (409, ALREADY_TAKEN)


async def test_body_that_is_not_json_is_a_bad_request_and_is_not_repeated(client):
    answer = await client.post(
        "/api/sign-up", content=f'{{"password": "{PASSWORD}"', headers={"Content-Type": "application/json"}
    )
    assert answer.status_code == 400
    assert answer.json() == {"error": {"type": "bad_request", "message": "body: JSON decode error"}}


async def test_other_dashboard_addresses_give_the_same_error_shape(client):
    await sign_up(client)
    answer = await client.put("/api/providers/northwind/mode", json={"mode": "unknown"})
    assert answer.status_code == 400
    assert answer.json()["error"].keys() == {"type", "message"}
    assert answer.json()["error"]["type"] == "bad_request"


@pytest.mark.parametrize(
    ("username", "email", "role", "status", "reason"),
    [
        ("raj", "other@example.com", "viewer", "waiting", "one_user_per_username"),
        ("other", "RAJ@example.com", "viewer", "waiting", "one_user_per_email"),
        ("other", "other@example.com", "owner", "waiting", "invalid input value for enum dashboard_user_role"),
        ("other", "other@example.com", "viewer", "blocked", "invalid input value for enum dashboard_user_status"),
    ],
)
async def test_database_itself_refuses_a_second_raj_and_unknown_values(
    client, engine, username, email, role, status, reason
):
    await sign_up(client)
    with pytest.raises(DBAPIError, match=reason):
        async with engine.begin() as conn:
            await conn.execute(
                text(
                    "INSERT INTO dashboard_users (username, email, password_hash, role, status) VALUES (:username,"
                    " :email, 'hash', CAST(:role AS dashboard_user_role), CAST(:status AS dashboard_user_status))"
                ),
                {"username": username, "email": email, "role": role, "status": status},
            )
