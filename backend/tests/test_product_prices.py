from decimal import Decimal

import pytest
from pydantic import ValidationError

from backend.app.domain.products import Price


def test_valid_price():
    price = Price(price="199.99", currency="USD")

    assert price.price == Decimal("199.99")
    assert price.currency == "USD"


def test_zero_price():
    price = Price(price="0", currency="USD")

    assert price.price == Decimal("0")


def test_negative_price_rejected():
    with pytest.raises(ValidationError):
        Price(price="-10", currency="USD")


def test_invalid_currency_length():
    with pytest.raises(ValidationError):
        Price(price="100", currency="US")


def test_optional_compare_at_price():
    price = Price(
        price="79.99",
        currency="USD",
        compare_at_price="99.99",
    )

    assert price.compare_at_price == Decimal("99.99")