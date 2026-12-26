"""An app's limits: requests a minute, tokens a minute and requests at once (US-15)."""
from datetime import datetime

from sqlalchemy.ext.asyncio import AsyncSession


async def check_limits(session: AsyncSession, app_id: int, now: datetime) -> None:
    """Refuse the request with a GatewayError if its app is at one of its limits.

    Everything is allowed for now: tasks 74 to 76 fill this.

    It's called in the transaction that saves the request as started, with the app's row already locked, so that two
    requests at the same moment can't both take the last place.
    """
