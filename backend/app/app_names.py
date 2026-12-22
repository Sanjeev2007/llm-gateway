"""App names: which are allowed, and which are taken."""
from sqlalchemy import literal_column, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import SIMPLE_NAME_SQL, App
from app.request_ids import INVALID_APP


class AppNameError(Exception):
    """The name can't be used. The text says why."""


def simple_name(name: str) -> str:
    """'Survey-Chat!' -> 'surveychat'. Two names with the same simple form are one name."""
    return "".join(char for char in name.lower() if char.isalnum())


async def check_app_name(session: AsyncSession, name: str) -> None:
    """Raise AppNameError if a new app can't have this name.

    The database has the same rules, for two people adding one name at the same moment.
    """
    simple = simple_name(name)
    if not simple:
        raise AppNameError("an app name needs at least one letter or number")
    # Request IDs of made-up keys start with this word, so no app can have it.
    if simple == INVALID_APP:
        raise AppNameError("app name already taken")
    if await session.scalar(select(App.id).where(literal_column(SIMPLE_NAME_SQL) == simple)) is not None:
        raise AppNameError("app name already taken")
