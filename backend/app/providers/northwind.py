import asyncio
from collections.abc import AsyncIterator

from app.providers.base import Provider, ProviderChunk


def _estimate_tokens(text: str) -> int:
    words = text.split()
    return max(1, len(words))


class NorthwindProvider(Provider):
    """Fake AI provider (Northwind AI) in normal mode."""

    company = "northwind"

    async def stream_chat(
        self, model: str, messages: list[dict[str, str]]
    ) -> AsyncIterator[ProviderChunk]:
        prompt_text = " ".join(m.get("content", "") for m in messages).strip()
        last_user_message = ""
        for message in reversed(messages):
            if message.get("role") == "user":
                last_user_message = message.get("content", "").strip()
                break

        reply = f"Northwind AI ({model}) received: {last_user_message or prompt_text}"
        tokens_in = _estimate_tokens(prompt_text)
        tokens_out = _estimate_tokens(reply)

        words = reply.split(" ")
        for index, word in enumerate(words):
            piece = word if index == 0 else f" {word}"
            await asyncio.sleep(0)
            yield ProviderChunk(text=piece)

        yield ProviderChunk(tokens_in=tokens_in, tokens_out=tokens_out)
