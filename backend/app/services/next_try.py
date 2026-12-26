"""What comes after a try that failed: the same provider once more, or nothing (US-13)."""
import asyncio

from app.core.settings import ModelConfig

# An overloaded provider that's asked again at once would only say no again.
RETRY_AFTER_SECONDS = 0.5


async def next_model(tried: list[ModelConfig], kind: str) -> ModelConfig | None:
    """The model to try next, or None when the request has failed. Waits first if it's a retry.

    `tried` is the model of each try so far, `kind` how the last one failed: one of FAILURE_KINDS.
    """
    if kind == "hiccup" and len(tried) == 1:
        await asyncio.sleep(RETRY_AFTER_SECONDS)
        return tried[0]
    return None
