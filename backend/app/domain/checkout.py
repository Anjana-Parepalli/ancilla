"""Provider-independent contracts for controlled checkout."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Literal
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, Field, model_validator

from backend.app.domain.assessment import DecisionAction
from backend.app.domain.controlled_offers import ControlledOffer, require_controlled_offer
from backend.app.services.shopping import ShoppingResult


class PurchaseManifest(BaseModel):
    """Immutable server-issued purchase terms."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    manifest_id: UUID
    shopping_snapshot_id: str

    product_id: str = Field(min_length=1)
    product_title: str = Field(min_length=1)
    variant_id: str | None = None

    controlled_offer_id: str = Field(min_length=1)
    merchant_id: str = Field(min_length=1)

    quantity: int = Field(ge=1, le=10)
    currency: Literal["USD"]

    unit_price: Decimal = Field(gt=0, max_digits=10, decimal_places=2)
    shipping: Decimal = Field(ge=0, max_digits=10, decimal_places=2)
    tax: Decimal = Field(ge=0, max_digits=10, decimal_places=2)
    total: Decimal = Field(gt=0, max_digits=10, decimal_places=2)

    created_at: datetime
    expires_at: datetime

    @model_validator(mode="after")
    def validate_manifest(self):
        if self.created_at.tzinfo is None:
            raise ValueError("created_at must be timezone-aware")

        if self.expires_at.tzinfo is None:
            raise ValueError("expires_at must be timezone-aware")

        if self.expires_at <= self.created_at:
            raise ValueError("Manifest must expire after creation")

        expected_total = (
            self.unit_price * self.quantity
            + self.shipping
            + self.tax
        )

        if self.total != expected_total:
            raise ValueError("Manifest total does not match its components")

        return self

    def is_expired(self) -> bool:
        return datetime.now(UTC) >= self.expires_at

def require_checkout_candidate(
    result: ShoppingResult,
    product_id: str,
) -> None:
    """Require a current recommendation for the selected product.

    This does not authorize payment or establish merchant control.
    """

    decision = result.decision

    if decision is None:
        raise ValueError("Shopping decision is missing")

    if decision.action != DecisionAction.RECOMMEND:
        raise ValueError(
            "Checkout requires a RECOMMEND decision"
        )

    if decision.candidate_id != product_id:
        raise ValueError(
            "Product is not the recommended candidate"
        )

    if not any(
        product.id == product_id
        for product in result.products
    ):
        raise ValueError(
            "Recommended product is absent from the snapshot"
        )


def issue_purchase_manifest(
    result: ShoppingResult,
    snapshot_id: str,
    offer: ControlledOffer,
    *,
    quantity: int = 1,
    ttl_minutes: int = 10,
) -> PurchaseManifest:
    """Issue purchase terms from a validated recommendation and offer.

    The caller must obtain the current browser-owned snapshot and
    resolve the offer from trusted server-side configuration.
    """

    require_checkout_candidate(result, offer.product_id)

    product = next(
        product
        for product in result.products
        if product.id == offer.product_id
    )

    require_controlled_offer(product, offer)

    if quantity != 1:
        raise ValueError("Sandbox checkout currently supports quantity 1")

    if ttl_minutes <= 0 or ttl_minutes > 30:
        raise ValueError("Invalid manifest lifetime")

    now = datetime.now(UTC)

    return PurchaseManifest(
        manifest_id=uuid4(),
        shopping_snapshot_id=snapshot_id,
        product_id=product.id,
        product_title=product.title,
        variant_id=None,
        controlled_offer_id=offer.offer_id,
        merchant_id=offer.merchant_id,
        quantity=quantity,
        currency="USD",
        unit_price=offer.unit_price,
        shipping=Decimal("0.00"),
        tax=Decimal("0.00"),
        total=offer.unit_price,
        created_at=now,
        expires_at=now + timedelta(minutes=ttl_minutes),
    )