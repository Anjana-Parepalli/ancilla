from time import perf_counter
from typing import Protocol

from pydantic import BaseModel, Field

from backend.app.domain.assessment import (
    CandidateAssessment,
    ClaimStatus,
    EvidenceOrigin,
    ShoppingDecision,
)
from backend.app.domain.catalog_assessment import CatalogAssessmentBatch
from backend.app.domain.policy import (
    LivePolicyContext,
    decide_live,
    investigation_candidates,
)
from backend.app.domain.products import Product
from backend.app.domain.requirements import ShoppingRequirements
from backend.app.services.assessment import assess_candidate
from backend.app.services.catalog_assessment import (
    merge_catalog_assessment,
    merge_external_evidence,
)
from backend.app.services.investigation import InvestigationResult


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


class InvestigationRecord(BaseModel):
    """One recorded external investigation attempt."""

    product_id: str
    claim: str
    outcome: str
    failure_reason: str | None = None
    failure_category: str | None = None

    source_url: str | None = None
    source_title: str | None = None
    evidence_excerpt: str | None = None
    evidence_explanation: str | None = None

    finding_status: str | None = None
    product_match: str | None = None

    retrieved_at: str | None = None

    decision_before: ShoppingDecision | None = None
    decision_after: ShoppingDecision | None = None


class ShoppingResult(BaseModel):
    requirements: ShoppingRequirements
    products: list[Product] = Field(default_factory=list)
    assessments: list[CandidateAssessment] = Field(default_factory=list)
    decision: ShoppingDecision | None = None

    investigations: list[InvestigationRecord] = Field(
        default_factory=list
    )


def build_investigation_context(
    result: ShoppingResult,
    *,
    max_investigations: int = 2,
) -> LivePolicyContext:
    """Build policy limits from persisted investigation history."""

    attempted = {
        (record.product_id, record.claim)
        for record in result.investigations
    }

    eligible = {
        (product_id, claim.claim)
        for product_id, claims in investigation_candidates(
            result.assessments
        ).items()
        for claim in claims
    }

    return LivePolicyContext(
        max_investigations=max_investigations,
        attempted_investigations=attempted,
        investigable_claims=eligible,
    )


def apply_investigation_result(
    shopping: ShoppingResult,
    product_id: str,
    claim: str,
    investigation: InvestigationResult,
    *,
    origin: EvidenceOrigin,
    max_investigations: int = 2,
) -> ShoppingResult:
    """Apply an investigation and recompute the shopping decision."""

    updated = shopping.model_copy(deep=True)

    if any(
        record.product_id == product_id and record.claim == claim
        for record in updated.investigations
    ):
        raise ValueError("Investigation has already been attempted")

    product_ids = {product.id for product in updated.products}

    if product_id not in product_ids:
        raise ValueError("Investigation product does not exist")

    assessment = next(
        (
            item for item in updated.assessments
            if item.product_id == product_id
        ),
        None,
    )

    if assessment is None:
        raise ValueError("Investigation assessment does not exist")

    if not any(
        item.claim == claim
        and item.status in {
            ClaimStatus.UNKNOWN,
            ClaimStatus.INSUFFICIENT,
            ClaimStatus.CONFLICTING,
        }
        for item in assessment.hard_constraints
    ):
        raise ValueError(
            "Investigation target is not an unresolved mandatory claim"
        )

    before = updated.decision

    finding = investigation.finding

    if (
        finding is not None
        and investigation.page is not None
        and investigation.outcome == "assessed"
    ):
        merged = merge_external_evidence(
            assessment=assessment,
            finding=finding,
            source_url=investigation.page.url,
            origin=origin,
        )

        updated.assessments = [
            merged if item.product_id == product_id else item
            for item in updated.assessments
        ]

    record = InvestigationRecord(
        product_id=product_id,
        claim=claim,
        outcome=investigation.outcome,
        source_url=(
            investigation.page.url
            if investigation.page is not None
            else None
        ),
        source_title=(
            investigation.page.title
            if investigation.page is not None
            else None
        ),
        evidence_excerpt=(
            finding.evidence_excerpt
            if finding is not None
            else None
        ),
        evidence_explanation=(
            finding.explanation
            if finding is not None
            else None
        ),
        finding_status=(
            finding.status.value
            if finding is not None
            else None
        ),
        product_match=(
            finding.product_match.value
            if finding is not None
            else None
        ),
        retrieved_at=(
            investigation.page.retrieved_at.isoformat()
            if investigation.page is not None
            else None
        ),
        decision_before=before,
    )

    updated.investigations.append(record)

    updated.decision = decide_live(
        requirements=updated.requirements,
        assessments=updated.assessments,
        context=build_investigation_context(
            updated,
            max_investigations=max_investigations,
        ),
    )

    record.decision_after = updated.decision

    return updated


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
            max_price=(
                requirements.budget
                if requirements.currency == "USD"
                else None
            ),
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