from abc import ABC, abstractmethod
from collections.abc import AsyncIterator
from dataclasses import dataclass

from app.text import clean_text


class ProviderError(Exception):
    """A try at a company failed. The text says how, and is saved on the part."""

    # What had arrived before it failed. Empty means nothing was written.
    words_received: str = ""


@dataclass(frozen=True)
class ProviderChunk:
    text: str = ""
    tokens_in: int | None = None
    tokens_out: int | None = None
    finish_reason: str | None = None


@dataclass(frozen=True)
class ProviderResult:
    reply: str
    tokens_in: int
    tokens_out: int
    model: str
    finish_reason: str = "stop"


class Provider(ABC):
    @abstractmethod
    def stream_chat(
        self, model: str, messages: list[dict[str, str]], max_tokens: int = 500
    ) -> AsyncIterator[ProviderChunk]:
        """Yield reply pieces and final token counts from the provider."""

    async def close(self) -> None:
        """Close what the provider holds open, when the gateway stops."""

    async def chat(
        self, model: str, messages: list[dict[str, str]], max_tokens: int = 500
    ) -> ProviderResult:
        """Collect the pieces into one full reply. Any failure comes out as a ProviderError."""
        pieces: list[str] = []
        tokens_in = 0
        tokens_out = 0
        finish_reason = "stop"

        try:
            async for chunk in self.stream_chat(model, messages, max_tokens=max_tokens):
                if chunk.text:
                    pieces.append(chunk.text)
                if chunk.tokens_in is not None:
                    tokens_in = chunk.tokens_in
                if chunk.tokens_out is not None:
                    tokens_out = chunk.tokens_out
                if chunk.finish_reason is not None:
                    finish_reason = chunk.finish_reason
        except ProviderError as error:
            error.words_received = "".join(pieces)
            raise
        except Exception as exc:
            # Only the kind of error: its text could hold anything, even a key.
            error = ProviderError(f"unexpected error: {type(exc).__name__}")
            error.words_received = "".join(pieces)
            raise error from exc

        return ProviderResult(
            reply=clean_text("".join(pieces)),
            tokens_in=tokens_in,
            tokens_out=tokens_out,
            model=model,
            finish_reason=finish_reason,
        )
