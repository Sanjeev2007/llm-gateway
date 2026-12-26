"""What comes after a try that failed: the same provider once more, its backup, or nothing (US-13, US-14)."""
import asyncio

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.clock import Clock
from app.core.settings import ModelConfig, Settings
from app.services.outages import is_up

# An overloaded provider that's asked again at once would only say no again.
RETRY_AFTER_SECONDS = 0.5


async def next_model(
    session_factory: async_sessionmaker[AsyncSession],
    asked: ModelConfig,
    tried: list[ModelConfig],
    kind: str,
    settings: Settings,
    clock: Clock,
) -> ModelConfig | None:
    """The model to try next, or None when the request has failed. Waits first if it's a retry.

    `asked` is the model the app asked for, `tried` that of each try so far, `kind` how the last one failed: one of
    FAILURE_KINDS. So at most 3 tries: the first, its retry and the backup. A provider that's marked down is never
    called, also when an admin did that since the last try.
    """
    if kind == "written_wrong":
        return None
    if kind == "hiccup" and len(tried) == 1:
        await asyncio.sleep(RETRY_AFTER_SECONDS)
        if await is_up(session_factory, tried[0].provider, clock):
            return tried[0]
    # The backup was the last one tried. It can be the first one too: the asked provider was marked down.
    if tried[-1] != asked:
        return None
    backup = settings.models[asked.backup_model]
    return backup if await is_up(session_factory, backup.provider, clock) else None
