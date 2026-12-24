"""The providers: fill their table from settings.yaml, and describe them for the dashboard."""
from datetime import datetime

from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

from app.core.errors import PROVIDER_LABELS, provider_label
from app.core.settings import FAKE_PROVIDER, Settings
from app.models import AiProvider
from app.services.outages import providers_down
from app.services.providers.base import Provider

RETRY_SECONDS = 5.0


def providers_in_settings(settings: Settings) -> list[str]:
    return sorted({cfg.provider for cfg in settings.models.values()})


async def fill_providers(engine: AsyncEngine, settings: Settings, now: datetime) -> None:
    """Add any provider named in settings.yaml that isn't in the table yet.

    Existing rows are left alone, so an admin's outage switch survives a restart.
    """
    names = providers_in_settings(settings)
    if not names:
        return
    stmt = insert(AiProvider).values([{"name": n, "created_at": now} for n in names]).on_conflict_do_nothing()
    async with engine.begin() as conn:
        await conn.execute(stmt)


def describe_provider(settings: Settings, callers: dict[str, Provider], name: str, is_down: bool) -> dict:
    """One provider as the Providers page and the Live map show it."""
    return {
        "name": name,
        "label": provider_label(name),
        "is_down": is_down,
        "models": [model.name for model in settings.models.values() if model.provider == name],
        "mode": callers[name].mode if name == FAKE_PROVIDER else None,
    }


async def describe_providers(
    session: AsyncSession, settings: Settings, callers: dict[str, Provider]
) -> list[dict]:
    """Every provider as the Providers page and the Live map show it."""
    down = await providers_down(session)
    # The labels are in the pages' order: OpenAI, Anthropic, Northwind AI.
    return [describe_provider(settings, callers, name, down[name]) for name in PROVIDER_LABELS if name in down]
