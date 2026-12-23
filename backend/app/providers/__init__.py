import os
import sys

from app.providers.base import Provider
from app.providers.northwind import NorthwindProvider
from app.providers.openai import OpenAIProvider


def build_providers() -> dict[str, Provider]:
    openai_key = os.environ.get("OPENAI_API_KEY", "")
    if not openai_key:
        print("Warning: OPENAI_API_KEY is missing in .env: requests to OpenAI will fail.", file=sys.stderr, flush=True)
    return {
        "northwind": NorthwindProvider(),
        "openai": OpenAIProvider(openai_key),
    }
