import os
import sys

from app.providers.anthropic import AnthropicProvider
from app.providers.base import Provider
from app.providers.northwind import NorthwindProvider
from app.providers.openai import OpenAIProvider


def _real_key(name: str, company: str) -> str:
    """The company's key from .env. A missing one is named now, and only fails that company's requests."""
    key = os.environ.get(name, "")
    if not key:
        print(f"Warning: {name} is missing in .env: requests to {company} will fail.", file=sys.stderr, flush=True)
    return key


def build_providers() -> dict[str, Provider]:
    return {
        "northwind": NorthwindProvider(),
        "openai": OpenAIProvider(_real_key("OPENAI_API_KEY", "OpenAI")),
        "anthropic": AnthropicProvider(_real_key("ANTHROPIC_API_KEY", "Anthropic")),
    }
