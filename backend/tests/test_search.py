"""Round 8's shared search: the `search` of an address, and columns that contain or start with it."""
from fastapi import FastAPI
import httpx
from pydantic import BaseModel
import pytest
from sqlalchemy import Text, column, select, text, values

from app.core.dashboard_errors import add_error_answers
from app.core.db import create_engine_for_url
from app.core.search import Search, contains, field_conditions, starts_with
from tests.conftest import TEST_DATABASE_URL

SAVED = [
    "Survey chat",
    "100% sure",
    "100 sure",
    "api_key",
    "apiXkey",
    r"C:\temp",
    "C:temp",
    "a/b",
    "Straße",
    "STRAẞE",
    "İstanbul",
    "done 🎉",
]


async def found(match, words: str) -> list[str]:
    """The saved texts the database finds, in the order above."""
    saved = values(column("word", Text), name="saved").data([(word,) for word in SAVED])
    engine = create_engine_for_url(TEST_DATABASE_URL)
    async with engine.connect() as conn:
        rows = (await conn.scalars(select(saved.c.word).where(match(saved.c.word, words)))).all()
    await engine.dispose()
    return list(rows)


@pytest.mark.parametrize(
    "words, expected",
    [
        ("VEY CH", ["Survey chat"]),
        ("0% s", ["100% sure"]),
        ("%", ["100% sure"]),
        ("api_", ["api_key"]),
        ("_", ["api_key"]),
        (r":\t", [r"C:\temp"]),
        ("\\", [r"C:\temp"]),
        ("/", ["a/b"]),
        ("straße", ["Straße", "STRAẞE"]),
        ("İST", ["İstanbul"]),
        ("🎉", ["done 🎉"]),
        ("nothing like it", []),
    ],
)
async def test_a_column_contains_the_words_as_plain_characters_whatever_the_capitals(words, expected):
    assert await found(contains, words) == expected


@pytest.mark.parametrize(
    "words, expected",
    [("SURVEY", ["Survey chat"]), ("chat", []), ("100%", ["100% sure"]), ("api_", ["api_key"]), ("İ", ["İstanbul"])],
)
async def test_a_column_starts_with_the_words(words, expected):
    assert await found(starts_with, words) == expected


async def test_the_database_plans_each_statement_for_its_own_values_or_a_repeated_search_gets_slow():
    engine = create_engine_for_url(TEST_DATABASE_URL)
    async with engine.connect() as conn:
        assert await conn.scalar(text("SHOW plan_cache_mode")) == "force_custom_plan"
    await engine.dispose()


class Body(BaseModel):
    search: Search = ""


async def ask(query: str = "", body: object = None) -> tuple[int, dict]:
    """What an address makes of `search`: in the address, or with a body in that."""
    app = FastAPI()
    add_error_answers(app)

    @app.get("/list")
    async def searched(search: Search = "") -> dict:
        return {"search": search}

    @app.post("/list")
    async def searched_by_body(sent: Body) -> dict:
        return {"search": sent.search}

    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        answer = await (client.get(f"/list{query}") if body is None else client.post("/list", json=body))
    return answer.status_code, answer.json()


@pytest.mark.parametrize(
    "query, search",
    [
        ("", ""),
        ("?search=", ""),
        ("?search=%20%20", ""),
        ("?search=%20Survey%20chat%09", "Survey chat"),
        ("?search=a%00b", "ab"),
        ("?search=%00%20", ""),
        ("?search=%25_%5C", "%_\\"),
        (f"?search={'x' * 254}", "x" * 254),
        (f"?search=%20{'x' * 254}%20", "x" * 254),
    ],
)
async def test_an_address_takes_the_search_without_spaces_around_it_and_zero_bytes(query, search):
    assert await ask(query) == (200, {"search": search})


async def test_broken_characters_in_the_address_dont_crash():
    status, answer = await ask("?search=a%ED%A0%80%FF")
    assert status == 200
    assert answer["search"].startswith("a")


@pytest.mark.parametrize("sent", [{"query": f"?search={'x' * 255}"}, {"body": {"search": "x" * 255}}])
async def test_a_search_of_more_than_254_characters_is_refused(sent):
    message = "search must be at most 254 characters"
    assert await ask(**sent) == (400, {"error": {"type": "bad_request", "message": message}})


@pytest.mark.parametrize(
    "body, search",
    [
        ({}, ""),
        ({"search": " \x00Survey chat\t"}, "Survey chat"),
        ({"search": f" {'x' * 254} "}, "x" * 254),
    ],
)
async def test_a_body_takes_the_search_the_same_way(body, search):
    assert await ask(body=body) == (200, {"search": search})


@pytest.mark.parametrize("value", [5, None, ["a"], {"a": "b"}, True])
async def test_a_search_in_a_body_that_isnt_text_is_refused(value):
    status, answer = await ask(body={"search": value})
    assert status == 400
    assert answer["error"]["type"] == "bad_request"
    assert answer["error"]["message"].startswith("search: ")


def read(search: str) -> list[tuple[str, str]]:
    """What a search of a list with the fields name and role asks for, as (field, value)."""
    fields = {name: lambda value, name=name: (name, value) for name in ("name", "role")}
    return field_conditions(search, fields, lambda words: ("plain", words))


@pytest.mark.parametrize(
    "search, asked",
    [
        ("", []),
        ("raj  iyer", [("plain", "raj  iyer")]),  # no field: as it was typed
        ("role:admin", [("role", "admin")]),
        ("ROLE:Admin", [("role", "Admin")]),
        ("role: admin", [("role", "admin")]),
        ("role:admin name:raj", [("role", "admin"), ("name", "raj")]),
        ("role:admin role:viewer", [("role", "admin"), ("role", "viewer")]),
        ("role:admin raj iyer", [("role", "admin"), ("plain", "raj iyer")]),
        ("raj role:admin iyer", [("role", "admin"), ("plain", "raj iyer")]),  # the order doesn't matter
        ('name:"raj iyer"', [("name", "raj iyer")]),
        ('name: "raj iyer" sam', [("name", "raj iyer"), ("plain", "sam")]),
        ('name:"raj iyer', [("name", "raj iyer")]),  # without the second quote
        ('name:""', []),
        ("role:", []),  # not finished yet
        ("role: role:", []),
        ("role: name:raj", [("name", "raj")]),
        ("team:red", [("plain", "team:red")]),  # no such field
        ("myrole:admin", [("plain", "myrole:admin")]),
        ('"raj iyer"', [("plain", '"raj iyer"')]),
    ],
)
def test_fields_are_read_from_what_is_typed_and_the_other_words_stay_one_text(search, asked):
    assert read(search) == asked
