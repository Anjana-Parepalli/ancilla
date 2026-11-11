"""Explicitly controlled offers eligible for Sandbox checkout."""

import json
from collections.abc import Mapping
from decimal import Decimal
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field

from backend.app.domain.products import Product


class ControlledOffer(BaseModel):
    """Server-configured Sandbox merchant offer."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    offer_id: str = Field(min_length=1)
    merchant_id: str = Field(min_length=1)

    product_id: str = Field(min_length=1)
    product_title: str = Field(min_length=1)

    currency: str = Field(pattern=r"^USD$")
    unit_price: Decimal = Field(
        gt=0,
        max_digits=10,
        decimal_places=2,
    )

    sandbox_only: bool = True


def require_controlled_offer(
    product: Product,
    offer: ControlledOffer,
) -> None:
    """Reject offers not explicitly eligible for Sandbox checkout."""

    if not offer.sandbox_only:
        raise ValueError("Only Sandbox offers are supported")

    if offer.product_id != product.id:
        raise ValueError("Controlled offer product ID mismatch")

    if offer.product_title != product.title:
        raise ValueError("Controlled offer product title mismatch")


def load_controlled_offers(
    path: Path,
) -> dict[str, ControlledOffer]:
    """Load trusted, server-configured Sandbox offers."""

    if not path.is_file():
        return {}

    raw = json.loads(path.read_text(encoding="utf-8"))

    if not isinstance(raw, list):
        raise ValueError("Controlled offers must be a JSON array")

    offers: dict[str, ControlledOffer] = {}

    for entry in raw:
        offer = ControlledOffer.model_validate(entry)

        if offer.offer_id in offers:
            raise ValueError(
                f"Duplicate controlled offer: {offer.offer_id}"
            )

        offers[offer.offer_id] = offer

    return offers


def resolve_controlled_offer(
    offers: Mapping[str, ControlledOffer],
    offer_id: str,
    product: Product,
) -> ControlledOffer:
    """Resolve only explicitly configured eligible offers."""

    offer = offers.get(offer_id)

    if offer is None:
        raise ValueError("Offer is not authorized for checkout")

    require_controlled_offer(product, offer)
    return offer