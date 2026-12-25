"""Request IDs like survey-chat_20261221_101500_8f3k: app, date, time, random part."""
from datetime import datetime
import re
import secrets
import string

# Goes where the app name goes when the key is made up: no key, so no app to name.
INVALID_APP = "invalid"
_RANDOM_CHARS = string.ascii_lowercase + string.digits


def app_slug(app_name: str) -> str:
    """'Survey chat' -> 'survey-chat', the form used inside request IDs."""
    return re.sub(r"[\W_]+", "-", app_name.lower()).strip("-")


def request_code_start(app_name: str | None, sent_at: datetime) -> str:
    """A code without its random end. app_name is None for a made-up key."""
    prefix = INVALID_APP if app_name is None else app_slug(app_name)
    local_time = sent_at.astimezone()  # the gateway machine's own time zone
    return f"{prefix}_{local_time:%Y%m%d_%H%M%S}_"


def make_request_code(app_name: str | None, sent_at: datetime) -> str:
    random_part = "".join(secrets.choice(_RANDOM_CHARS) for _ in range(4))
    return request_code_start(app_name, sent_at) + random_part
