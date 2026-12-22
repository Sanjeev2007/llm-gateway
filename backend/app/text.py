"""Text that came from outside."""


def clean_text(value: str) -> str:
    """Text that can be stored and sent: no zero bytes and no broken characters."""
    return value.replace("\x00", "").encode("utf-8", "replace").decode("utf-8")
