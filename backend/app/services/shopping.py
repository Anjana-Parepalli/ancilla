from time import perf_counter
from typing import Protocol

from pydantic import BaseModel, Field

from backend.app.domain.products import Product
from backend.app.domain.requirements import ShoppingRequirements


class RequirementInterpreter(Protocol):
    """Interprets natural-language shopping requests."""

    def interpret(self, request: str) -> ShoppingRequirements:
        ...


class ProductCatalog(Protocol):
    """Searches for products."""

    def search(
        self,
        query: str,
        limit: int = 10,
        max_price: float | None = None,
    ) -> list[Product]:
        ...


class ShoppingResult(BaseModel):
    """Requirements and products returned by a shopping search."""

    requirements: ShoppingRequirements
    products: list[Product] = Field(default_factory=list)


class ShoppingService:
    """Coordinates request interpretation and product discovery."""

    def __init__(
        self,
        interpreter: RequirementInterpreter,
        catalog: ProductCatalog,
    ):
        self.interpreter = interpreter
        self.catalog = catalog

    def search(
        self,
        request: str,
        limit: int = 10,
    ) -> ShoppingResult:
        start = perf_counter()

        requirements = self.interpreter.interpret(request)

        after_interpretation = perf_counter()

        products = self.catalog.search(
            query=requirements.search_query,
            limit=limit,
            max_price=None,
        )

        after_search = perf_counter()

        print(
            f"Gemini interpretation: "
            f"{after_interpretation - start:.2f}s"
        )

        print(
            f"Channel3 search: "
            f"{after_search - after_interpretation:.2f}s"
        )

        print(
            f"Total shopping time: "
            f"{after_search - start:.2f}s"
        )

        return ShoppingResult(
            requirements=requirements,
            products=products,
        )