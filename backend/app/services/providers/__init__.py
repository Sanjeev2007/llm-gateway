import os
import sys

from app.core.key_cleaning import REAL_KEY_NAMES
from app.core.settings import FAKE_PROVIDER
from app.services.providers.anthropic import AnthropicProvider
from app.services.providers.base import Provider
from app.services.providers.northwind import NorthwindProvider
from app.services.providers.openai import OpenAIProvider


def _real_key(provider_name: str) -> str:
    """The provider's key from .env. A missing one is named now, and only fails that provider's requests."""
    name = REAL_KEY_NAMES[provider_name]
    key = os.environ.get(name, "").strip()
    if not key:
        warning = f"Warning: {name} is missing in .env: requests to {provider_name} will fail."
        print(warning, file=sys.stderr, flush=True)
    return key


def build_providers() -> dict[str, Provider]:
    return {
        FAKE_PROVIDER: NorthwindProvider(),
        "openai": OpenAIProvider(_real_key("OpenAI")),
        "anthropic": AnthropicProvider(_real_key("Anthropic")),
    }
