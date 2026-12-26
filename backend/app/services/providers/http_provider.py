"""What the real providers share: each is called over plain HTTP and replies with a stream of events.
Their own libraries aren't used, because they retry by themselves, and here next_try.py decides about that."""
import asyncio
from collections.abc import AsyncIterator, Callable
from contextlib import suppress

import httpx

from app.core.text import clean_text
from app.services.providers.base import Provider, ProviderError

# What kind of failure a number is, unless the error says it's about money. Any other number is a hiccup.
KINDS_BY_STATUS = {
    400: "written_wrong",
    401: "key_refused",
    402: "out_of_money",
    403: "key_refused",
    404: "written_wrong",
    413: "written_wrong",
    422: "written_wrong",
    429: "too_fast",
}
# Shorter than the wait for the first words. Otherwise a connection that can't be made would count as silence, and not
# as a hiccup, which is tried once more.
CONNECT_SECONDS = 5
# How long to wait for the last bytes of an answer, which normally come together with what's before them.
REST_SECONDS = 1
# Tells from a provider's error whether it's about money. Each provider says that in its own way.
IsAboutMoney = Callable[[dict], bool]


def _error_in(body: object) -> dict:
    """The error a provider sent. Empty if it isn't in the shape they use, such as a proxy's error page."""
    error = body.get("error") if isinstance(body, dict) else None
    return error if isinstance(error, dict) else {}


def _words_of(error: dict, otherwise: str) -> str:
    """The provider's own words, as text that can be saved."""
    return clean_text(str(error.get("message") or otherwise))


def stopped_midway(provider_name: str, event: dict, is_about_money: IsAboutMoney) -> ProviderError:
    """An error in the middle of a reply. It comes after a 200, so only its type says what kind it is."""
    error = _error_in(event)
    kind = "too_fast" if error.get("type") == "rate_limit_error" else "hiccup"
    words = _words_of(error, "it gave no reason")
    return ProviderError(
        f"{provider_name} stopped in the middle of the reply: {words}",
        "out_of_money" if is_about_money(error) else kind,
    )


async def check_accepted(response: httpx.Response, provider_name: str, is_about_money: IsAboutMoney) -> None:
    """Fail, saying how, if the provider turned the request down."""
    if response.status_code == 200:
        return
    if response.status_code == 401:
        # Not its own words: they can repeat the key.
        raise ProviderError(f"401: {provider_name} refused the key", "key_refused")
    try:
        async with asyncio.timeout(REST_SECONDS):
            await response.aread()
        error = _error_in(response.json())
    except (httpx.HTTPError, TimeoutError, ValueError):  # it didn't arrive, or isn't JSON: the number still says enough
        error = {}
    kind = "out_of_money" if is_about_money(error) else KINDS_BY_STATUS.get(response.status_code, "hiccup")
    words = _words_of(error, response.reason_phrase)
    raise ProviderError(f"{response.status_code}: {words}", kind, words)


async def event_data(response: httpx.Response) -> AsyncIterator[bytes]:
    """The data of each event in a streamed reply. Lines end at a newline only: httpx's aiter_lines also
    splits at characters such as U+2028, which can stand unescaped inside a reply's JSON."""
    rest = b""
    async for block in response.aiter_bytes():
        *lines, rest = (rest + block).split(b"\n")
        for line in lines:
            if line.startswith(b"data:"):
                yield line.removeprefix(b"data:").strip()


async def read_rest(events: AsyncIterator[bytes]) -> None:
    """After a complete reply: read to the very end, so that the connection can be used again. If it breaks or stays
    open, only the connection is lost. The reply is there, and asking for another would be paid twice."""
    with suppress(httpx.HTTPError, TimeoutError):
        async with asyncio.timeout(REST_SECONDS):
            async for _ in events:
                pass


class HttpProvider(Provider):
    """A real provider, with one HTTP client that is made once and closed when the gateway stops."""

    def __init__(self, api_key: str, base_url: str) -> None:
        self.api_key = api_key
        self.client = httpx.AsyncClient(
            base_url=base_url,
            # Once connected, base.py gives up on a silent provider, by the words and not by what's sent.
            timeout=httpx.Timeout(None, connect=CONNECT_SECONDS),
            # The apps' own limits say how many requests run at once. With httpx's limit of 100, many that are given up
            # on at the same moment would fill the places for good, and no request would reach the provider any more.
            limits=httpx.Limits(max_connections=None, max_keepalive_connections=20),
        )

    async def close(self) -> None:
        await self.client.aclose()
