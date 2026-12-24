"""What the real providers share: each is called over plain HTTP and replies with a stream of events.
Their own libraries aren't used, because they retry by themselves and Phase 1 has no retry."""
from collections.abc import AsyncIterator

import httpx

from app.core.text import clean_text
from app.services.providers.base import Provider, ProviderError


def _words_of(error_body: dict) -> str:
    """The provider's own words from an error it sent, as text that can be saved."""
    return clean_text(str(error_body["error"]["message"]))


def stopped_midway(provider_name: str, event: dict) -> ProviderError:
    return ProviderError(f"{provider_name} stopped in the middle of the reply: {_words_of(event)}")


async def check_accepted(response: httpx.Response, provider_name: str) -> None:
    """Fail, saying how, if the provider turned the request down."""
    if response.status_code == 200:
        return
    if response.status_code == 401:
        raise ProviderError(f"401: {provider_name} refused the key")  # not its own words: they can repeat the key
    await response.aread()
    try:
        words = _words_of(response.json())
    except (ValueError, KeyError, TypeError):  # not the provider's error shape, such as a proxy's error page
        words = response.reason_phrase
    raise ProviderError(f"{response.status_code}: {words}")


async def event_data(response: httpx.Response) -> AsyncIterator[bytes]:
    """The data of each event in a streamed reply. Lines end at a newline only: httpx's aiter_lines also
    splits at characters such as U+2028, which can stand unescaped inside a reply's JSON."""
    rest = b""
    async for block in response.aiter_bytes():
        *lines, rest = (rest + block).split(b"\n")
        for line in lines:
            if line.startswith(b"data:"):
                yield line.removeprefix(b"data:").strip()


class HttpProvider(Provider):
    """A real provider, with one HTTP client that is made once and closed when the gateway stops."""

    def __init__(self, api_key: str, base_url: str) -> None:
        self.api_key = api_key
        # No timeout: in Phase 1 the gateway waits for a silent provider. Giving up on one is Phase 2.
        self.client = httpx.AsyncClient(base_url=base_url, timeout=None)

    async def close(self) -> None:
        await self.client.aclose()
