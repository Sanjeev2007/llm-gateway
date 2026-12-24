"""Money as the dashboard sends it."""
from decimal import Decimal

import pytest

from app.core.text import money_text


@pytest.mark.parametrize(
    "amount, shown",
    [
        ("50", "50.00"),
        ("0.5", "0.50"),
        ("0.0001024", "0.0001024"),
        ("1E-7", "0.0000001"),
        ("8.0E-7", "0.0000008"),  # what a price times tokens can give
        ("5E+1", "50.00"),
        ("12.3400", "12.34"),
        ("-0.5", "-0.50"),
        ("0E-7", "0.00"),
    ],
)
def test_money_has_every_decimal_and_never_an_exponent(amount, shown):
    assert money_text(Decimal(amount)) == shown


def test_no_amount_stays_empty():
    assert money_text(None) is None
