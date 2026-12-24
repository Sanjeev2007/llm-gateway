"""App names: only letters and numbers count, and some names are refused."""
import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from app.core.dashboard_errors import DashboardError
from scripts.seed import seed

SAME_NAME = ["Survey chat", "survey-chat", "SURVEY CHAT!", "survey_chat"]


async def _add_app(engine, name: str) -> None:
    async with engine.begin() as conn:
        await conn.execute(text("INSERT INTO apps (name) VALUES (:n)"), {"n": name})


@pytest.mark.parametrize("name", SAME_NAME)
async def test_a_name_that_differs_only_in_symbols_or_capitals_is_taken(engine, key_secret, name):
    await seed(engine, "Survey chat")
    with pytest.raises(DashboardError, match="app name already taken"):
        await seed(engine, name)


async def test_a_deleted_apps_name_stays_taken(engine, key_secret):
    await seed(engine, "Survey chat")
    async with engine.begin() as conn:
        await conn.execute(text("UPDATE apps SET is_deleted = true"))
    with pytest.raises(DashboardError, match="app name already taken"):
        await seed(engine, "survey-chat")


@pytest.mark.parametrize(
    ("name", "reason"),
    [("!!!", "at least one letter or number"), ("", "at least one letter or number"), ("Invalid", "already taken")],
)
async def test_a_name_that_is_never_allowed(engine, key_secret, name, reason):
    with pytest.raises(DashboardError, match=reason):
        await seed(engine, name)


@pytest.mark.parametrize("name", [*SAME_NAME, "!!!", "", "Invalid"])
async def test_the_database_refuses_it_too(engine, name):
    await _add_app(engine, "Survey chat")
    with pytest.raises(IntegrityError):
        await _add_app(engine, name)


@pytest.mark.parametrize(
    ("name", "same_name"),
    [("Survey Chat 2!", "survey-chat-2"), ("CAFÉ-2", "café 2"), ("日本 アプリ", "日本アプリ"), ("Ключ_1", "ключ 1"),
     ("हिन्दी", "हिन्दी!")],
)
async def test_letters_of_every_alphabet_count(engine, key_secret, name, same_name):
    await seed(engine, name)
    with pytest.raises(DashboardError, match="app name already taken"):
        await seed(engine, same_name)


async def test_a_number_only_python_knows_is_refused_like_a_symbol(engine, key_secret):
    # For Python "²" is a number, for the database it isn't.
    with pytest.raises(DashboardError, match="at least one letter or number"):
        await seed(engine, "²")
