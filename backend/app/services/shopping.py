from time import perf_counter
from typing import Protocol

from pydantic import BaseModel, Field

from backend.app.domain.assessment import CandidateAssessment, ShoppingDecision
from backend.app.domain.catalog_assessment import CatalogAssessmentBatch
from backend.app.domain.policy import (
    LivePolicyContext,
    decide_live,
)
from backend.app.domain.products import Product
from backend.app.domain.requirements import ShoppingRequirements
from backend.app.services.assessment import assess_candidate
from backend.app.services.catalog_assessment import merge_catalog_assessment


class RequirementInterpreter(Protocol):
    def interpret(self, request: str) -> ShoppingRequirements:
        ...

    def assess_catalog(
        self,
        requirements: ShoppingRequirements,
        products: list[Product],
    ) -> CatalogAssessmentBatch:
        ...


class ProductCatalog(Protocol):
    def search(
        self,
        query: str,
        limit: int = 10,
        max_price: float | None = None,
    ) -> list[Product]:
        ...


class ShoppingResult(BaseModel):
    requirements: ShoppingRequirements
    products: list[Product] = Field(default_factory=list)
    assessments: list[CandidateAssessment] = Field(default_factory=list)
    decision: ShoppingDecision | None = None


class ShoppingService:
    """Coordinates product discovery and catalog assessment."""

    def __init__(
        self,
        interpreter: RequirementInterpreter,
        catalog: ProductCatalog,
    ):
        self.interpreter = interpreter
        self.catalog = catalog

    def discover(
        self,
        request: str,
        limit: int = 10,
    ) -> ShoppingResult:
        """Interpret a request and discover products."""

        start = perf_counter()

        requirements = self.interpreter.interpret(request)

        after_interpretation = perf_counter()

        products = self.catalog.search(
            query=requirements.search_query,
            limit=limit,
            max_price=None,
        )

        assessments = [
            assess_candidate(product, requirements)
            for product in products
        ]

        print(
            f"Gemini interpretation: "
            f"{after_interpretation - start:.2f}s"
        )

        print(
            f"Channel3 discovery + deterministic assessment: "
            f"{perf_counter() - after_interpretation:.2f}s"
        )

        return ShoppingResult(
            requirements=requirements,
            products=products,
            assessments=assessments,
        )

    def assess(
        self,
        discovered: ShoppingResult,
    ) -> ShoppingResult:
        """Assess catalog claims for previously discovered products."""

        start = perf_counter()

        requirements = discovered.requirements
        products = discovered.products

        if not products:
            result = discovered.model_copy(deep=True)

            result.decision = decide_live(
                requirements=result.requirements,
                assessments=result.assessments,
                context=LivePolicyContext(
                    max_investigations=0,
                ),
            )

            return result

        needs_catalog_assessment = bool(
            requirements.hard_constraints or requirements.preferences
        )

        if not needs_catalog_assessment:
            result = discovered.model_copy(deep=True)

            result.decision = decide_live(
                requirements=result.requirements,
                assessments=result.assessments,
                context=LivePolicyContext(
                    max_investigations=0,
                ),
            )

            return result

        if len(discovered.assessments) != len(products):
            raise ValueError(
                "Preliminary assessments do not match products"
            )

        product_ids = [product.id for product in products]
        assessment_ids = [
            assessment.product_id
            for assessment in discovered.assessments
        ]

        if (
            len(set(product_ids)) != len(product_ids)
            or product_ids != assessment_ids
        ):
            raise ValueError(
                "Invalid product or preliminary assessment identities"
            )

        batch = self.interpreter.assess_catalog(
            requirements,
            products,
        )

        catalog_by_id = {
            item.product_id: item
            for item in batch.assessments
        }

        if (
            len(catalog_by_id) != len(batch.assessments)
            or set(catalog_by_id) != set(product_ids)
        ):
            raise ValueError(
                "Invalid catalog assessment product coverage"
            )

        assessments = [
            merge_catalog_assessment(
                deterministic=assessment,
                catalog=catalog_by_id[product.id],
                product=product,
            )
            for product, assessment in zip(
                products,
                discovered.assessments,
                strict=True,
            )
        ]

        print(
            f"Gemini catalog assessment: "
            f"{perf_counter() - start:.2f}s"
        )

        decision = decide_live(
            requirements=requirements,
            assessments=assessments,
            context=LivePolicyContext(
                max_investigations=0,
            ),
        )

        return ShoppingResult(
            requirements=requirements,
            products=products,
            assessments=assessments,
            decision=decision,
        )

    def search(
        self,
        request: str,
        limit: int = 10,
    ) -> ShoppingResult:
        """Run discovery and assessment in one operation."""

        start = perf_counter()

        discovered = self.discover(
            request=request,
            limit=limit,
        )

        result = self.assess(discovered)

        print(
            f"Total shopping time: "
            f"{perf_counter() - start:.2f}s"
        )

        return result