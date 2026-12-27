"""The providers' real keys: which ones there are, and taking them out of text that came from a provider (US-03)."""
import os

# Where each provider's key is in .env. A key that isn't listed here can't be read, so none is forgotten below.
REAL_KEY_NAMES = {"OpenAI": "OPENAI_API_KEY", "Anthropic": "ANTHROPIC_API_KEY"}


def _real_keys() -> list[str]:
    # Without spaces around it: a key typed with one in .env can come back without it.
    keys = (os.environ.get(name, "").strip() for name in REAL_KEY_NAMES.values())
    return [key for key in keys if key]


def without_real_keys(text: str) -> str:
    """The text with every real key in it replaced. Do this before cutting the text: half a key isn't found."""
    for key in _real_keys():
        text = text.replace(key, "[key removed]")
    return text


class KeyCleaner:
    """Takes the real keys out of a text that comes in pieces. A key can be split over several, so the last characters
    are held back for as long as they could be the start of one."""

    def __init__(self) -> None:
        self._held = ""

    def clean(self, piece: str) -> str:
        """What can be passed on now."""
        text = without_real_keys(self._held + piece)
        keys = _real_keys()
        # The longest end of the text that a key starts with.
        lengths = range(min(len(text), max(map(len, keys), default=0)), 0, -1)
        held = next((n for n in lengths if any(key.startswith(text[-n:]) for key in keys)), 0)
        self._held = text[len(text) - held :]
        return text[: len(text) - held]

    def rest(self) -> str:
        """What was held back, once no more pieces come."""
        return self._held
