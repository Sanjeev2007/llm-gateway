"""Northwind AI: the fake provider. It misbehaves on command (US-08a)."""
import asyncio
from collections.abc import AsyncIterator

from app.services.providers.base import Provider, ProviderChunk, ProviderError

DEFAULT_MODE = "normal"

# Modes that refuse straight away: what the provider would say, and the kind of failure that is.
REFUSALS = {
    "error": ("500 server error", "hiccup"),
    "too_many_requests": ("429 too many requests", "too_fast"),
    "out_of_money": ("402 out of money: this account has no credit left", "out_of_money"),
    "written_wrong": ("400 written wrong: the provider can't read this request", "written_wrong"),
}
MODES = (DEFAULT_MODE, "slow", "never_starts", "stops_halfway", *REFUSALS)

# Slow mode: this long before each word, but a long reply isn't slower than the total.
SLOW_SECONDS_PER_WORD = 2.0
SLOW_SECONDS_TOTAL = 20.0


def mode_words(mode: str) -> str:
    """A mode as the dashboard's pick words it: "never_starts" is "Never starts"."""
    return mode.replace("_", " ").capitalize()


def _estimate_tokens(text: str) -> int:
    words = text.split()
    return max(1, len(words))


async def _silence() -> None:
    """The provider says nothing more, for ever."""
    await asyncio.Event().wait()


class NorthwindProvider(Provider):
    def __init__(self) -> None:
        # Kept in memory only, so a restart goes back to normal.
        self.mode = DEFAULT_MODE
        # One save of the mode at a time, so that each audit record follows on from the one before.
        self.changing_mode = asyncio.Lock()

    async def stream_chat(
        self, model: str, messages: list[dict[str, str]], max_tokens: int = 500
    ) -> AsyncIterator[ProviderChunk]:
        mode = self.mode  # a change while this reply is being written doesn't affect it
        if mode in REFUSALS:
            raise ProviderError(*REFUSALS[mode])
        if mode == "never_starts":
            await _silence()

        prompt_text = " ".join(m["content"] for m in messages).strip()
        last_user_message = next((m["content"].strip() for m in reversed(messages) if m["role"] == "user"), "")
        reply = f"Northwind AI ({model}) received: {last_user_message or prompt_text}"
        cut = _estimate_tokens(reply) > max_tokens
        words = reply.split()[:max_tokens] if cut else reply.split(" ")
        tokens_out = len(words) if cut else _estimate_tokens(reply)
        pause = min(SLOW_SECONDS_PER_WORD, SLOW_SECONDS_TOTAL / len(words)) if mode == "slow" else 0

        for index, word in enumerate(words):
            if mode == "stops_halfway" and index == max(1, len(words) // 2):
                await _silence()
            await asyncio.sleep(pause)
            yield ProviderChunk(text=word if index == 0 else f" {word}")

        yield ProviderChunk(
            tokens_in=_estimate_tokens(prompt_text),
            tokens_out=tokens_out,
            finish_reason="length" if cut else "stop",
        )
