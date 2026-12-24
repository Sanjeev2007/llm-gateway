"""Finding the app that a dashboard address is about."""
from typing import Annotated

from fastapi import Path
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dashboard_errors import not_found, out_of_date
from app.core.db import LARGEST_INTEGER
from app.models import App

AppId = Annotated[int, Path(ge=1, le=LARGEST_INTEGER)]


async def find_app(session: AsyncSession, app_id: int, lock: bool = False) -> App:
    """The app, also when it's deleted: its page can still be opened."""
    app = await session.get(App, app_id, with_for_update=lock)
    if app is None:
        raise not_found("There is no such app")
    return app


async def lock_app(session: AsyncSession, app_id: int) -> App:
    """The app, locked until the caller's transaction ends. Every change to an app starts with this.

    So of two admins changing one app at once, the second sees what the first did.
    """
    app = await find_app(session, app_id, lock=True)
    if app.is_deleted:
        raise out_of_date("This app was deleted")
    return app
