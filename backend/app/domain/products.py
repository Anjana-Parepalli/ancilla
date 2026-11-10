from decimal import Decimal
from typing import Any

from pydantic import BaseModel, Field


class Price(BaseModel):
    price: Decimal = Field(ge=0)
    currency: str = Field(min_length=3, max_length=3)
    compare_at_price: Decimal | None = Field(default=None, ge=0)


class Offer(BaseModel):
    url: str
    domain: str
    price: Price
    availability: str | None = None
    condition: str | None = None


class VariantValue(BaseModel):
    label: str
    product_id: str | None = None
    exists: bool = True
    available: bool | None = None


class VariantOption(BaseModel):
    name: str
    values: list[VariantValue] = Field(default_factory=list)


class Variants(BaseModel):
    options: list[VariantOption] = Field(default_factory=list)
    selected: list[dict[str, Any]] = Field(default_factory=list)


class Product(BaseModel):
    id: str
    title: str
    description: str | None = None

    brands: list[dict[str, Any]] = Field(default_factory=list)
    category: dict[str, Any] | None = None
    images: list[dict[str, Any]] = Field(default_factory=list)

    key_features: list[str] = Field(default_factory=list)
    structured_attributes: dict[str, Any] = Field(default_factory=dict)

    offers: list[Offer] = Field(default_factory=list)
    variants: Variants | None = None

    ratings: dict[str, Any] | None = None