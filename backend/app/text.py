"""Text that came from outside, and money as text."""
from decimal import Decimal


def clean_text(value: str) -> str:
    """Text that can be stored and sent: no zero bytes and no broken characters."""
    return value.replace("\x00", "").encode("utf-8", "replace").decode("utf-8")


def money_text(amount: Decimal | None) -> str | None:
    """An amount as the dashboard sends it: every decimal, at least 2, and never "1E-7"."""
    if amount is None:
        return None
    dollars, _, decimals = f"{amount:f}".partition(".")
    return f"{dollars}.{decimals.rstrip('0').ljust(2, '0')}"
