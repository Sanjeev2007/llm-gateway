from abc import ABC, abstractmethod
import asyncio
from collections.abc import AsyncIterator
from dataclasses import dataclass

from app.core.key_cleaning import without_real_keys
from app.core.settings import ReplyTimeouts
from app.core.text import clean_text


class ProviderError(Exception):
    """A try at a provider failed. The text says how, and is saved on the attempt.

    `kind` is one of FAILURE_KINDS in models/requests.py. A failure nobody knows is a hiccup. `words` are the
    provider's own, for the app when it has to change its request."""

    # What had arrived before it failed. No words: nothing was written. No count: the provider hadn't told it yet.
    words_received: str = ""
    tokens_in: int | None = None
    tokens_out: int | None = None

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
    is_last: bool = False  # the reply is complete, with its token counts


@dataclass(frozen=True)
class ProviderResult:
    reply: str
    tokens_in: int
    tokens_out: int
    model: str
    finish_reason: str = "stop"


async def _in_time(pieces: AsyncIterator[ProviderChunk], timeouts: ReplyTimeouts) -> AsyncIterator[ProviderChunk]:
    """The pieces of a reply as they come, until the provider is silent or writes for too long.

    Only words count, not the signs of life that a provider sends without any. Giving up stops the provider's code where
    it waits. That closes the connection, so the provider stops writing and charging."""
    now = asyncio.get_running_loop().time
    ends_by = now() + timeouts.total
    words_by = now() + timeouts.first_words
    silence = f"no words within {timeouts.first_words:g} seconds"
    while True:
        try:
            async with asyncio.timeout_at(min(words_by, ends_by)):
                piece = await anext(pieces)
        except StopAsyncIteration:
            return
        except TimeoutError:
            why = silence if words_by < ends_by else f"not finished after {timeouts.total:g} seconds"
            raise ProviderError(f"{why} (timeout)", "silent") from None
        yield piece
        if piece.is_last:
            # Nothing can go wrong with it any more, so no timeout either. The provider's code still ends the connection.
            async for _ in pieces:
                pass
            return
        if piece.text:
            words_by = now() + timeouts.silence
            silence = f"no new words for {timeouts.silence:g} seconds"


class Provider(ABC):
    @abstractmethod
    def stream_chat(
        self, model: str, messages: list[dict[str, str]], max_tokens: int = 500
    ) -> AsyncIterator[ProviderChunk]:
        """Yield the pieces of the reply, and each token count as soon as the provider tells it: a reply that breaks off
        is paid for by them."""

    async def close(self) -> None:
        """Close what the provider holds open, when the gateway stops."""

    async def chat(
        self,
        model: str,
        messages: list[dict[str, str]],
        max_tokens: int = 500,
        timeouts: ReplyTimeouts | None = None,
    ) -> ProviderResult:
        """Collect the pieces into one full reply. Any failure comes out as a ProviderError.

        Everything a provider says passes through here, so this is where the real keys are taken out."""
        pieces: list[str] = []
        tokens_in = None
        tokens_out = None
        finish_reason = "stop"

        try:
            in_pieces = self.stream_chat(model, messages, max_tokens=max_tokens)
            async for chunk in _in_time(in_pieces, timeouts or ReplyTimeouts()):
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
            error.tokens_in, error.tokens_out = tokens_in, tokens_out
            # Not "from exc": a traceback printed later would show the first error's text, key and all.
            raise error from None

        return ProviderResult(
            reply=without_real_keys(clean_text("".join(pieces))),
            tokens_in=tokens_in or 0,
            tokens_out=tokens_out or 0,
            model=model,
            finish_reason=finish_reason,
        )
