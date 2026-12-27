"""OpenAI's request and reply format, the one format every app uses."""
from dataclasses import dataclass
from datetime import datetime
import json

from app.core.errors import bad_request
from app.core.settings import ModelConfig, Settings
from app.core.text import clean_text
from app.services.providers.base import ProviderResult


@dataclass(frozen=True)
class ChatRequest:
    model: ModelConfig
    messages: list[dict[str, str]]
    max_tokens: int


def _parse_max_tokens(raw_max_tokens: object, settings: Settings) -> int:
    if raw_max_tokens is None:
        return settings.short_reply_limit
    if isinstance(raw_max_tokens, bool) or not isinstance(raw_max_tokens, int) or raw_max_tokens <= 0:
        raise bad_request("max_tokens must be a whole number above 0")
    return min(raw_max_tokens, settings.long_reply_limit)


def parse_chat_request(raw_body: bytes, settings: Settings, default_model: str) -> ChatRequest:
    """Check the request. Raises a "bad request" error that says what's wrong.

    `default_model` is the app's. Only a request without "model" gets it: an empty or wrong one is still refused."""
    try:
        body = json.loads(raw_body)
    except (ValueError, RecursionError):
        raise bad_request("request body must be valid JSON") from None
    if not isinstance(body, dict):
        raise bad_request("request body must be a JSON object")

    model = body.get("model", default_model)
    if not isinstance(model, str) or not model.strip():
        raise bad_request("model is required")
    model = model.strip()

    messages = body.get("messages")
    if not isinstance(messages, list) or len(messages) == 0:
        raise bad_request("messages must be a non-empty list")

    cleaned: list[dict[str, str]] = []
    for message in messages:
        if not isinstance(message, dict):
            raise bad_request("each message must be an object with role and content")
        role = message.get("role")
        content = text_of(message.get("content"))
        if not isinstance(role, str) or not role.strip():
            raise bad_request("each message must have a non-empty role")
        if not content.strip():
            raise bad_request("each message must have non-empty content")
        cleaned.append({"role": clean_text(role.strip()), "content": clean_text(content)})

    if body.get("stream"):
        raise bad_request("streaming is not supported")

    max_tokens = _parse_max_tokens(body.get("max_tokens"), settings)

    model_config = settings.models.get(model)
    if model_config is None:
        raise bad_request(f"unknown model '{model}'")
    return ChatRequest(model=model_config, messages=cleaned, max_tokens=max_tokens)


def text_of(content: object) -> str:
    """The text of a message, sent as plain text or as a list of text parts.
    Empty if any of it isn't text, so nothing the app sent is dropped silently."""
    if isinstance(content, str):
        return content
    if not isinstance(content, list):
        return ""
    texts = [part.get("text") if isinstance(part, dict) and part.get("type") == "text" else None for part in content]
    return "\n".join(texts) if all(isinstance(text, str) for text in texts) else ""


def format_reply(request_code: str, sent_at: datetime, result: ProviderResult) -> dict:
    return {
        "id": request_code,
        "object": "chat.completion",
        "created": int(sent_at.timestamp()),
        "model": result.model,
        "choices": [
            {
                "index": 0,
                "message": {"role": "assistant", "content": result.reply},
                "finish_reason": result.finish_reason,
            }
        ],
        "usage": {
            "prompt_tokens": result.tokens_in,
            "completion_tokens": result.tokens_out,
            "total_tokens": result.tokens_in + result.tokens_out,
        },
    }
