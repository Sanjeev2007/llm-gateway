"""Fill the Companies table from settings.yaml."""
import asyncio

from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncEngine

from app.models import Company
from app.settings import Settings

RETRY_SECONDS = 5.0


def companies_in_settings(settings: Settings) -> list[str]:
    return sorted({cfg.company for cfg in settings.models.values()})


async def fill_companies(engine: AsyncEngine, settings: Settings) -> None:
    """Add any company named in settings.yaml that isn't in the table yet.

    Existing rows are left alone, so an admin's outage switch survives a restart.
    """
    names = companies_in_settings(settings)
    if not names:
        return
    stmt = insert(Company).values([{"name": n} for n in names]).on_conflict_do_nothing()
    async with engine.begin() as conn:
        await conn.execute(stmt)


async def fill_companies_once_possible(engine: AsyncEngine, settings: Settings) -> None:
    """Keep trying until it works: the database was down when the gateway started."""
    while True:
        await asyncio.sleep(RETRY_SECONDS)
        try:
            await fill_companies(engine, settings)
        except Exception:  # noqa: BLE001, S112 - still down, and the start already said so
            continue
        print("The database is back: companies table filled.", flush=True)
        return
