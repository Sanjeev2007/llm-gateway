from abc import ABC, abstractmethod
from collections.abc import AsyncIterator
from dataclasses import dataclass

from app.core.key_cleaning import without_real_keys
from app.core.text import clean_text


class ProviderError(Exception):
    """A try at a provider failed. The text says how, and is saved on the attempt.

    `kind` is one of FAILURE_KINDS in models/requests.py. A failure nobody knows is a hiccup. `words` are the
    provider's own, for the app when it has to change its request."""

    # What had arrived before it failed. Empty means nothing was written.
    words_received: str = ""

    def __init__(self, text: str, kind: str = "hiccup", words: str | None = None) -> None:
        super().__init__(text)
        self.kind = kind
        self.words = words or text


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
        """Collect the pieces into one full reply. Any failure comes out as a ProviderError.

        Everything a provider says passes through here, so this is where the real keys are taken out."""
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
        except Exception as exc:  # noqa: BLE001 - every failure comes out as a ProviderError
            # Of an unexpected error only the kind: its text could hold anything.
            known = exc if isinstance(exc, ProviderError) else ProviderError(f"unexpected error: {type(exc).__name__}")
            error = ProviderError(
                without_real_keys(str(known)), known.kind, words=without_real_keys(known.words)
            )
            error.words_received = "".join(pieces)
            # Not "from exc": a traceback printed later would show the first error's text, key and all.
            raise error from None

        return ProviderResult(
            reply=without_real_keys(clean_text("".join(pieces))),
            tokens_in=tokens_in,
            tokens_out=tokens_out,
            model=model,
            finish_reason=finish_reason,
        )
