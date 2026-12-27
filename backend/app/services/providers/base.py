from abc import ABC, abstractmethod
import asyncio
from collections.abc import AsyncIterator
from contextlib import aclosing, asynccontextmanager
from dataclasses import dataclass

from app.core.key_cleaning import KeyCleaner, without_real_keys
from app.core.settings import ReplyTimeouts
from app.core.text import clean_text


class ProviderError(Exception):
    """A try at a provider failed. The text says how, and is saved on the attempt.

    `kind` is one of FAILURE_KINDS in models/requests.py. A failure nobody knows is a hiccup, and None says that it
    isn't the provider's. `words` are the provider's own, for the app when it has to change its request."""

    # What had arrived before it failed. No count of tokens: the provider hadn't told it yet.
    words_received: str = ""  # without an end that could be half a real key
    characters_written: int = 0  # of all of it, which is what's paid for
    tokens_in: int | None = None
    tokens_out: int | None = None

    def __init__(self, text: str, kind: str | None = "hiccup", words: str | None = None) -> None:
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


class Listener:
    """An app that gets its reply word by word, as it's written, and can hang up at any moment.

    The provider never waits for the app: what it hasn't taken yet lies in `words`. That's at most one reply, which is
    kept whole for the log anyway."""

    def __init__(self) -> None:
        self.words: asyncio.Queue[str | None] = asyncio.Queue()  # None: that was all
        self.has_words = False  # from here on there's no way back to another try
        self.model = ""  # the one that writes
        self.gone: str | None = None  # why nobody listens any more
        self._reading: asyncio.Timeout | None = None

    def tell(self, words: str) -> None:
        self.has_words = True
        self.words.put_nowait(words)

    def hang_up(self, why: str) -> None:
        if self.gone:  # only once: a timeout that's already ending can't be set again
            return
        self.gone = why
        if self._reading:
            self._reading.reschedule(0)

    @asynccontextmanager
    async def until_it_hangs_up(self) -> AsyncIterator[None]:
        """For reading from a provider: a hang-up stops what runs in here, and nothing else, such as a save."""
        try:
            if self.gone:
                raise TimeoutError
            async with asyncio.timeout(None) as self._reading:
                yield
        except TimeoutError:
            if not self.gone:
                raise
            raise ProviderError(self.gone, kind=None) from None
        finally:
            self._reading = None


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
                # A piece that was already there comes without waiting, and then no timeout is noticed.
                if now() >= ends_by and not piece.is_last:
                    raise TimeoutError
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
        listener: Listener | None = None,
    ) -> ProviderResult:
        """Collect the pieces into one full reply, and tell each to the listener as it comes, if the app streams. Any
        failure comes out as a ProviderError.

        Everything a provider says passes through here, so this is where the real keys are taken out."""
        listener = listener or Listener()
        listener.model = model
        keys = KeyCleaner()
        written: list[str] = []
        characters = 0
        tokens_in = None
        tokens_out = None
        finish_reason = "stop"
        is_complete = False

        def tell(words: str) -> None:
            if words:
                written.append(words)
                listener.tell(words)

        try:
            async with (
                listener.until_it_hangs_up(),
                aclosing(self.stream_chat(model, messages, max_tokens=max_tokens)) as pieces,
                aclosing(_in_time(pieces, timeouts or ReplyTimeouts())) as pieces_in_time,
            ):
                async for chunk in pieces_in_time:
                    characters += len(chunk.text)
                    tell(keys.clean(clean_text(chunk.text)))
                    if chunk.tokens_in is not None:
                        tokens_in = chunk.tokens_in
                    if chunk.tokens_out is not None:
                        tokens_out = chunk.tokens_out
                    if chunk.finish_reason is not None:
                        finish_reason = chunk.finish_reason
                    is_complete = chunk.is_last
        except Exception as exc:  # noqa: BLE001 - every failure comes out as a ProviderError
            if not is_complete:  # after its end only the app can hang up, and the reply is there
                # Of an unexpected error only the kind: its text could hold anything.
                known = (
                    exc if isinstance(exc, ProviderError) else ProviderError(f"unexpected error: {type(exc).__name__}")
                )
                error = ProviderError(without_real_keys(str(known)), known.kind, words=without_real_keys(known.words))
                error.words_received, error.characters_written = "".join(written), characters
                error.tokens_in, error.tokens_out = tokens_in, tokens_out
                # Not "from exc": a traceback printed later would show the first error's text, key and all.
                raise error from None

        tell(keys.rest())
        return ProviderResult(
            reply="".join(written),
            tokens_in=tokens_in or 0,
            tokens_out=tokens_out or 0,
            model=model,
            finish_reason=finish_reason,
        )
