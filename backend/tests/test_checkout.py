from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import uuid4

import pytest
from pydantic import ValidationError

from backend.app.domain.checkout import PurchaseManifest
from backend.app.domain.controlled_offers import (
    ControlledOffer,
    load_controlled_offers,
    resolve_controlled_offer,
)
from backend.app.domain.products import Product


def make_manifest(**overrides):
    now = datetime.now(UTC)

    values = {
        "manifest_id": uuid4(),
        "shopping_snapshot_id": "snapshot-1",
        "product_id": "product-1",
        "product_title": "Demo Headphones",
        "variant_id": None,
        "controlled_offer_id": "controlled-demo-offer",
        "merchant_id": "ancilla-sandbox",
        "quantity": 1,
        "currency": "USD",
        "unit_price": Decimal("49.99"),
        "shipping": Decimal("0.00"),
        "tax": Decimal("0.00"),
        "total": Decimal("49.99"),
        "created_at": now,
        "expires_at": now + timedelta(minutes=10),
    }

    values.update(overrides)
    return PurchaseManifest(**values)


def test_valid_manifest():
    manifest = make_manifest()
    assert manifest.total == Decimal("49.99")
    assert not manifest.is_expired()


def test_rejects_incorrect_total():
    with pytest.raises(ValidationError):
        make_manifest(total=Decimal("50.00"))


def test_rejects_expired_at_creation():
    now = datetime.now(UTC)

    with pytest.raises(ValidationError):
        make_manifest(
            created_at=now,
            expires_at=now - timedelta(minutes=1),
        )


def test_manifest_is_frozen():
    manifest = make_manifest()

    with pytest.raises(ValidationError):
        manifest.total = Decimal("1.00")


def test_empty_registry_denies_checkout(tmp_path):
    offers = load_controlled_offers(
        tmp_path / "nonexistent.json"
    )
    product = Product(id="p1", title="Test product")

    with pytest.raises(ValueError, match="not authorized"):
        resolve_controlled_offer(offers, "offer-1", product)


def test_matching_controlled_offer():
    product = Product(id="p1", title="Test product")

    offer = ControlledOffer(
        offer_id="offer-1",
        merchant_id="ancilla-sandbox",
        product_id="p1",
        product_title="Test product",
        currency="USD",
        unit_price=Decimal("49.99"),
    )

    resolved = resolve_controlled_offer(
        {"offer-1": offer},
        "offer-1",
        product,
    )

    assert resolved == offer


def test_rejects_different_product():
    product = Product(id="p2", title="Other product")

    offer = ControlledOffer(
        offer_id="offer-1",
        merchant_id="ancilla-sandbox",
        product_id="p1",
        product_title="Test product",
        currency="USD",
        unit_price=Decimal("49.99"),
    )

    with pytest.raises(ValueError, match="mismatch"):
        resolve_controlled_offer(
            {"offer-1": offer},
            "offer-1",
            product,
        )