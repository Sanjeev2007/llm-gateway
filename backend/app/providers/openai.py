"""OpenAI, over plain HTTP: the company's own library retries by itself, and Phase 1 has no retry."""
from collections.abc import AsyncIterator
import json

import httpx

from app.providers.base import Provider, ProviderChunk, ProviderError
from app.text import clean_text

BASE_URL = "https://api.openai.com/v1"


def _words_of(error_body: dict) -> str:
    """OpenAI's own words from an error it sent, as text that can be saved."""
    return clean_text(str(error_body["error"]["message"]))


def _how_it_refused(response: httpx.Response) -> str:
    if response.status_code == 401:
        return "401: OpenAI refused the key"  # not its own words: they repeat part of the key
    try:
        words = _words_of(response.json())
    except (ValueError, KeyError, TypeError):  # not OpenAI's error shape, such as a proxy's error page
        words = response.reason_phrase
    return f"{response.status_code}: {words}"


async def _lines(response: httpx.Response) -> AsyncIterator[bytes]:
    """Lines that end at a newline only. httpx's aiter_lines also splits at characters such as U+2028,
    which can stand unescaped inside a reply's JSON."""
    rest = b""
    async for block in response.aiter_bytes():
        *lines, rest = (rest + block).split(b"\n")
        for line in lines:
            yield line


class OpenAIProvider(Provider):
    def __init__(self, api_key: str) -> None:
        self.api_key = api_key
        # No timeout: in Phase 1 the gateway waits for a silent company. Giving up on one is Phase 2.
        self.client = httpx.AsyncClient(base_url=BASE_URL, timeout=None)

    async def close(self) -> None:
        await self.client.aclose()

    async def stream_chat(
        self, model: str, messages: list[dict[str, str]], max_tokens: int = 500
    ) -> AsyncIterator[ProviderChunk]:
        if not self.api_key:
            raise ProviderError("OPENAI_API_KEY is missing in .env")
        body = {
            "model": model,
            "messages": messages,
            "max_completion_tokens": max_tokens,
            "reasoning_effort": "none",  # thinking is paid for, and could use up the whole reply limit
            "stream": True,
            "stream_options": {"include_usage": True},  # with pieces, token counts only come if asked for
        }
        headers = {"Authorization": f"Bearer {self.api_key}"}
        finished = counted = False
        async with self.client.stream("POST", "/chat/completions", json=body, headers=headers) as response:
            if response.status_code != 200:
                await response.aread()
                raise ProviderError(_how_it_refused(response))
            async for line in _lines(response):
                if not line.startswith(b"data:"):
                    continue
                data = line.removeprefix(b"data:").strip()
                if data == b"[DONE]":
                    finished = True  # read on to the very end, so the connection can be used again
                    continue
                event = json.loads(data)
                if event.get("error"):
                    raise ProviderError(f"OpenAI stopped in the middle of the reply: {_words_of(event)}")
                for choice in event["choices"]:
                    text = choice["delta"].get("content") or ""
                    yield ProviderChunk(text=text, finish_reason=choice.get("finish_reason"))
                if usage := event.get("usage"):
                    counted = True
                    yield ProviderChunk(tokens_in=usage["prompt_tokens"], tokens_out=usage["completion_tokens"])
        if not finished:
            raise ProviderError("OpenAI's reply was cut off before its end")
        if not counted:
            raise ProviderError("OpenAI's reply ended without token counts")
