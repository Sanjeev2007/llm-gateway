"""Text that came from outside, and money as text."""
from decimal import ROUND_HALF_UP, Decimal


def clean_text(value: str) -> str:
    """Text that can be stored and sent: no zero bytes and no broken characters."""
    return value.replace("\x00", "").encode("utf-8", "replace").decode("utf-8")


def money_text(amount: Decimal | None) -> str | None:
    """An amount as the dashboard sends it: every decimal, at least 2, and never "1E-7"."""
    if amount is None:
        return None
    dollars, _, decimals = f"{amount:f}".partition(".")
    return f"{dollars}.{decimals.rstrip('0').ljust(2, '0')}"


def rounded_money(amount: Decimal) -> str:
    """An amount for a person to read, such as "$1,234.50", rounded like formatMoney in the dashboard's code."""
    if 0 < amount < Decimal("0.0001"):
        return "<$0.0001"
    smallest = "0.0001" if 0 < amount < Decimal("0.01") else "0.01"
    rounded = amount.quantize(Decimal(smallest), ROUND_HALF_UP)
    return f"{'-' if rounded < 0 else ''}${abs(rounded):,}"
