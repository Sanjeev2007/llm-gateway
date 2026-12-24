import os
import sys

from app.core.key_cleaning import REAL_KEY_NAMES
from app.services.providers.anthropic import AnthropicProvider
from app.services.providers.base import Provider
from app.services.providers.northwind import NorthwindProvider
from app.services.providers.openai import OpenAIProvider


def _real_key(company: str) -> str:
    """The company's key from .env. A missing one is named now, and only fails that company's requests."""
    name = REAL_KEY_NAMES[company]
    key = os.environ.get(name, "").strip()
    if not key:
        print(f"Warning: {name} is missing in .env: requests to {company} will fail.", file=sys.stderr, flush=True)
    return key


def build_providers() -> dict[str, Provider]:
    return {
        "northwind": NorthwindProvider(),
        "openai": OpenAIProvider(_real_key("OpenAI")),
        "anthropic": AnthropicProvider(_real_key("Anthropic")),
    }
