"""The providers' real keys: which ones there are, and taking them out of text that came from a provider (US-03)."""
import os

# Where each provider's key is in .env. A key that isn't listed here can't be read, so none is forgotten below.
REAL_KEY_NAMES = {"OpenAI": "OPENAI_API_KEY", "Anthropic": "ANTHROPIC_API_KEY"}


def without_real_keys(text: str) -> str:
    """The text with every real key in it replaced. Do this before cutting the text: half a key isn't found."""
    for name in REAL_KEY_NAMES.values():
        # Without spaces around it: a key typed with one in .env can come back without it.
        key = os.environ.get(name, "").strip()
        if key:
            text = text.replace(key, "[key removed]")
    return text
