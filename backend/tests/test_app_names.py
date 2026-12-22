"""App names: only letters and numbers count, and some names are refused."""
import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from app.app_names import AppNameError, simple_name
from app.models import SIMPLE_NAME_SQL
from scripts.seed import seed

SAME_NAME = ["Survey chat", "survey-chat", "SURVEY CHAT!", "survey_chat"]


async def _add_app(engine, name: str) -> None:
    async with engine.begin() as conn:
        await conn.execute(text("INSERT INTO apps (name) VALUES (:n)"), {"n": name})


@pytest.mark.parametrize("name", SAME_NAME)
async def test_a_name_that_differs_only_in_symbols_or_capitals_is_taken(engine, key_secret, name):
    await seed(engine, "Survey chat")
    with pytest.raises(AppNameError, match="app name already taken"):
        await seed(engine, name)


async def test_a_deleted_apps_name_stays_taken(engine, key_secret):
    await seed(engine, "Survey chat")
    async with engine.begin() as conn:
        await conn.execute(text("UPDATE apps SET deleted = true"))
    with pytest.raises(AppNameError, match="app name already taken"):
        await seed(engine, "survey-chat")


@pytest.mark.parametrize(
    ("name", "reason"),
    [("!!!", "at least one letter or number"), ("", "at least one letter or number"), ("Invalid", "already taken")],
)
async def test_a_name_that_is_never_allowed(engine, key_secret, name, reason):
    with pytest.raises(AppNameError, match=reason):
        await seed(engine, name)


@pytest.mark.parametrize("name", [*SAME_NAME, "!!!", "", "Invalid"])
async def test_the_database_refuses_it_too(engine, name):
    await _add_app(engine, "Survey chat")
    with pytest.raises(IntegrityError):
        await _add_app(engine, name)


@pytest.mark.parametrize("name", ["Survey Chat 2!", "CAFÉ-2", "日本 アプリ", "Ключ_1", "हिन्दी"])
async def test_the_code_and_the_database_agree_on_what_a_letter_is(engine, name):
    async with engine.connect() as conn:
        in_database = await conn.scalar(text(f"SELECT {SIMPLE_NAME_SQL} FROM (SELECT CAST(:n AS text) AS name) t"), {"n": name})
    assert simple_name(name) == in_database
