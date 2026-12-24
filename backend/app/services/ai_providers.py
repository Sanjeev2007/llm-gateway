"""Fill the table of providers from settings.yaml."""
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncEngine

from app.core.settings import Settings
from app.models import Company

RETRY_SECONDS = 5.0


def providers_in_settings(settings: Settings) -> list[str]:
    return sorted({cfg.provider for cfg in settings.models.values()})


async def fill_providers(engine: AsyncEngine, settings: Settings) -> None:
    """Add any provider named in settings.yaml that isn't in the table yet.

    Existing rows are left alone, so an admin's outage switch survives a restart.
    """
    names = providers_in_settings(settings)
    if not names:
        return
    stmt = insert(Company).values([{"name": n} for n in names]).on_conflict_do_nothing()
    async with engine.begin() as conn:
        await conn.execute(stmt)
