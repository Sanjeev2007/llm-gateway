"""A reply that the app gets in pieces, as it's written (US-32).

Getting the reply, saving it and paying for it run in a task of their own, apart from the app's connection. So a
connection that closes only stops the provider: what was written by then is still saved and paid for.
"""
import asyncio
from collections.abc import AsyncIterator, Coroutine
import logging

from starlette.responses import Response, StreamingResponse
from starlette.types import Message, Receive, Scope, Send

from app.core.errors import GatewayError, cut_off, internal_error
from app.models import APP_HUNG_UP, GATEWAY_STOPPED
from app.schemas.chat_format import StreamFormat, backup_header
from app.services.providers.base import Listener, ProviderResult

log = logging.getLogger(__name__)

# How long an app may leave a piece lying there: as long as a whole reply may take. Without this, an app that stops
# reading would keep a task and the rest of its reply in memory for as long as it's connected. The connection itself,
# with the 64 KB that wait in it, stays until the app closes it: the server has no way to cut it off.
SECONDS_TO_TAKE_A_PIECE = 60
SECONDS_TO_FINISH = 5


class StreamedReply(Response):
    """The answer to an app that asked for streaming. It starts with the first word: before that, a failure is still
    an error with its own number."""

    def __init__(
        self,
        replying: Coroutine[None, None, ProviderResult],
        listener: Listener,
        stream_format: StreamFormat,
        running: set[asyncio.Task],
    ) -> None:
        super().__init__()
        self._listener = listener
        self._format = stream_format
        self._reply = asyncio.create_task(replying)
        running.add(self._reply)
        self._reply.add_done_callback(running.discard)
        self._reply.add_done_callback(self._note_the_end)
        self._error: GatewayError | None = None  # known once there are no more words

    def _note_the_end(self, reply: asyncio.Task) -> None:
        # Read here, also when nobody listens any more: Python reports an error that nobody has read as a bug.
        error = cut_off(GATEWAY_STOPPED) if reply.cancelled() else reply.exception()
        if error and not isinstance(error, GatewayError):
            log.error("%s: its reply ended with an unexpected error", self._format.request_code, exc_info=error)
            error = internal_error()
        self._error = error
        self._listener.words.put_nowait(None)

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        async def send_in_time(message: Message) -> None:
            async with asyncio.timeout(SECONDS_TO_TAKE_A_PIECE):
                await send(message)

        watching = asyncio.create_task(self._notice_a_hang_up(receive))
        try:
            first_words = await self._next_words()
            if first_words is None and self._error:
                await self._error.to_response(self._format.request_code)(scope, receive, send_in_time)
                return
            # From the first word on, no other model can take over: so it's known who answers.
            headers = {"Cache-Control": "no-cache"} | backup_header(self._format.asked, self._listener.model)
            # After a hang-up this goes on to the end, and the server drops what's sent.
            events = StreamingResponse(self._events(first_words), media_type="text/event-stream", headers=headers)
            await events.stream_response(send_in_time)
        except TimeoutError:
            log.warning("%s: the app stopped reading its reply", self._format.request_code)
            self._listener.hang_up(APP_HUNG_UP)
        except asyncio.CancelledError:  # stopped too, while the app was slow to take a piece
            self._listener.hang_up(GATEWAY_STOPPED)
            raise
        finally:
            watching.cancel()

    async def _notice_a_hang_up(self, receive: Receive) -> None:
        while (await receive())["type"] != "http.disconnect":
            pass
        self._listener.hang_up(APP_HUNG_UP)

    async def _next_words(self) -> str | None:
        try:
            return await self._listener.words.get()
        except asyncio.CancelledError:
            # The server cancels what still runs as it stops. The app still listens, so it's told how its reply ended.
            self._listener.hang_up(GATEWAY_STOPPED)
            asyncio.current_task().uncancel()
            return await self._listener.words.get()

    async def _events(self, words: str | None) -> AsyncIterator[bytes]:
        yield self._format.words(self._listener.model, role="assistant", content="")
        while words is not None:
            yield self._format.words(self._listener.model, content=words)
            words = await self._next_words()
        # By now the request is saved. So an app that asks again right after the end isn't told that its last request
        # is still running, and one that closes the connection there hasn't hung up.
        yield self._format.error(self._error) if self._error else self._format.end(self._reply.result())


async def finish_replies(running: set[asyncio.Task]) -> None:
    """As the gateway stops: give the replies that were just cut off a moment to be saved."""
    if running:
        await asyncio.wait(running, timeout=SECONDS_TO_FINISH)
