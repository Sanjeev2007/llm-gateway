"""OpenAI. Apps already use its format, so messages go out as they are."""
from collections.abc import AsyncIterator
import json

from app.services.providers.base import ProviderChunk, ProviderError
from app.services.providers.http_provider import HttpProvider, check_accepted, event_data, read_rest, stopped_midway

# OpenAI says "out of money" with a 429, the same number as "too fast". Only these tell them apart.
OUT_OF_MONEY_CODES = {
    "credit_balance_exhausted",
    "organization_spend_limit_exceeded",
    "project_spend_limit_exceeded",
    "api_key_spend_limit_exceeded",
    "organization_usage_limit_exceeded",
}


def _is_about_money(error: dict) -> bool:
    # As text, because a code in another shape, such as a list, can't be looked up.
    return error.get("type") == "insufficient_quota" or str(error.get("code")) in OUT_OF_MONEY_CODES


class OpenAIProvider(HttpProvider):
    def __init__(self, api_key: str) -> None:
        super().__init__(api_key, "https://api.openai.com/v1")

    async def stream_chat(
        self, model: str, messages: list[dict[str, str]], max_tokens: int = 500
    ) -> AsyncIterator[ProviderChunk]:
        if not self.api_key:
            raise ProviderError("OPENAI_API_KEY is missing in .env", "key_refused")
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
            await check_accepted(response, "OpenAI", _is_about_money)
            events = event_data(response)
            async for data in events:
                if data == b"[DONE]":
                    finished = True
                    break
                event = json.loads(data)
                if event.get("error"):
                    raise stopped_midway("OpenAI", event, _is_about_money)
                for choice in event["choices"]:
                    text = choice["delta"].get("content") or ""
                    yield ProviderChunk(text=text, finish_reason=choice.get("finish_reason"))
                if usage := event.get("usage"):
                    counted = True
                    yield ProviderChunk(tokens_in=usage["prompt_tokens"], tokens_out=usage["completion_tokens"])
            if finished and counted:
                yield ProviderChunk(is_last=True)
                await read_rest(events)
        if not finished:
            raise ProviderError("OpenAI's reply was cut off before its end")
        if not counted:
            raise ProviderError("OpenAI's reply ended without token counts")
