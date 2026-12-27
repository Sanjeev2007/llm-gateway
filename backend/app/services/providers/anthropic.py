"""Anthropic. Requests are turned into its format, and its replies back into OpenAI's."""
from collections.abc import AsyncIterator
import json

from app.services.providers.base import ProviderChunk, ProviderError
from app.services.providers.http_provider import HttpProvider, check_accepted, event_data, read_rest, stopped_midway

API_VERSION = "2026-10-21"
# Why a reply ended, in OpenAI's words. A reason that isn't listed is passed on as it is.
FINISH_REASONS = {
    "end_turn": "stop",
    "max_tokens": "length",
    "model_context_window_exceeded": "length",  # cut off too, at the model's own limit
    "refusal": "content_filter",
}
# OpenAI's two names for instructions. Anthropic takes them apart from the messages.
INSTRUCTION_ROLES = ("system", "developer")


def _is_about_money(error: dict) -> bool:
    """A spend limit I set myself comes as a 400 with no code of its own, so it can't be told apart here."""
    details = error.get("details")
    code = details.get("error_code") if isinstance(details, dict) else None
    return error.get("type") == "billing_error" or code == "enforced_spend_limit_reached"


class AnthropicProvider(HttpProvider):
    def __init__(self, api_key: str) -> None:
        super().__init__(api_key, "https://api.anthropic.com/v1")

    async def stream_chat(
        self, model: str, messages: list[dict[str, str]], max_tokens: int = 500
    ) -> AsyncIterator[ProviderChunk]:
        if not self.api_key:
            raise ProviderError("ANTHROPIC_API_KEY is missing in .env", "key_refused")
        # Nothing else is changed. A chat with only instructions, or one that ends with an assistant message,
        # can't be put in Anthropic's format without changing what the app asked.
        instructions = [message for message in messages if message["role"] in INSTRUCTION_ROLES]
        body = {
            "model": model,
            "messages": [message for message in messages if message["role"] not in INSTRUCTION_ROLES],
            "max_tokens": max_tokens,
            "thinking": {"type": "disabled"},  # on unless turned off, and paid for as output
            "stream": True,
        }
        if instructions:
            body["system"] = [{"type": "text", "text": message["content"]} for message in instructions]
        headers = {"x-api-key": self.api_key, "anthropic-version": API_VERSION}
        counts: dict = {}  # Anthropic's counts are totals so far, so a later one replaces an earlier one
        finished = False
        async with self.client.stream("POST", "/messages", json=body, headers=headers) as response:
            await check_accepted(response, "Anthropic", _is_about_money)
            events = event_data(response)
            async for data in events:
                event = json.loads(data)
                if event["type"] == "error":
                    raise stopped_midway("Anthropic", event, _is_about_money)
                if event["type"] == "message_start":
                    # Only the input: the output count here is a first figure, not what was written.
                    counts["input_tokens"] = event["message"]["usage"]["input_tokens"]
                    yield ProviderChunk(tokens_in=counts["input_tokens"])
                elif event["type"] == "content_block_delta" and event["delta"]["type"] == "text_delta":
                    yield ProviderChunk(text=event["delta"]["text"])
                elif event["type"] == "message_delta":
                    counts |= {name: count for name, count in event.get("usage", {}).items() if count is not None}
                    reason = event["delta"].get("stop_reason")
                    yield ProviderChunk(
                        tokens_in=counts.get("input_tokens"),
                        tokens_out=counts.get("output_tokens"),
                        finish_reason=FINISH_REASONS.get(reason, reason),
                    )
                elif event["type"] == "message_stop":
                    finished = True
                    break
            counted = {"input_tokens", "output_tokens"} <= counts.keys()
            if finished and counted:
                yield ProviderChunk(is_last=True)
                await read_rest(events)
        if not finished:
            raise ProviderError("Anthropic's reply was cut off before its end")
        if not counted:
            raise ProviderError("Anthropic's reply ended without token counts")
