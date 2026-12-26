"""Money as the dashboard sends it."""
from decimal import Decimal

import pytest

from app.core.text import money_text, rounded_money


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


@pytest.mark.parametrize(
    "amount, shown",
    [
        ("50", "$50.00"),
        ("22.1500437", "$22.15"),
        ("0", "$0.00"),
        ("0.01", "$0.01"),
        ("0.0012", "$0.0012"),
        ("0.0000001", "<$0.0001"),
        ("1.005", "$1.01"),
        ("1234567.5", "$1,234,567.50"),
        ("-0.5", "-$0.50"),
        ("-0.001", "$0.00"),
    ],
)
def test_money_in_an_email_is_rounded_as_the_dashboard_shows_it(amount, shown):
    assert rounded_money(Decimal(amount)) == shown
