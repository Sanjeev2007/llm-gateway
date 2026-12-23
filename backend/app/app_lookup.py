"""Finding the app that a dashboard address is about."""
from typing import Annotated

from fastapi import Path
from sqlalchemy.ext.asyncio import AsyncSession

from app.dashboard_errors import not_found, out_of_date
from app.models import App

AppId = Annotated[int, Path(le=2**31 - 1)]  # the largest id there can be


async def lock_app(session: AsyncSession, app_id: int) -> App:
    """The app, locked until the caller's transaction ends. Every change to an app starts with this.

    So of two admins changing one app at once, the second sees what the first did.
    """
    app = await session.get(App, app_id, with_for_update=True)
    if app is None:
        raise not_found("There is no such app")
    if app.deleted:
        raise out_of_date("This app was deleted")
    return app
