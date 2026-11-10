from backend.app.domain.assessment import (
    ClaimStatus,
    EvidenceOrigin,
    Feasibility,
)
from backend.app.domain.catalog_assessment import (
    CatalogAssessmentBatch,
    CatalogClaim,
    CatalogProductAssessment,
)
from backend.app.domain.products import Offer, Price, Product
from backend.app.domain.requirements import ShoppingRequirements
from backend.app.services.shopping import ShoppingService


class FakeInterpreter:
    def interpret(self, request):
        return ShoppingRequirements(
            search_query="wireless headphones",
            budget=200,
            currency="USD",
            hard_constraints=["Active noise cancellation"],
            preferences=["Long battery life"],
            clarification_needed=[],
        )

    def assess_catalog(self, requirements, products):
        return CatalogAssessmentBatch(
            assessments=[
                CatalogProductAssessment(
                    product_id="headphones-1",
                    hard_constraints=[
                        CatalogClaim(
                            claim="Active noise cancellation",
                            status=ClaimStatus.SUPPORTED,
                            explanation="Listed in key features.",
                            evidence_fields=["key_features[0]"],
                        )
                    ],
                    preferences=[
                        CatalogClaim(
                            claim="Long battery life",
                            status=ClaimStatus.UNKNOWN,
                            explanation=(
                                "No battery-life information available."
                            ),
                        )
                    ],
                )
            ]
        )


class FakeCatalog:
    def search(self, query, limit=10, max_price=None):
        return [
            Product(
                id="headphones-1",
                title="Example Headphones",
                key_features=["Active noise cancellation"],
                offers=[
                    Offer(
                        url="https://example.com/headphones",
                        domain="example.com",
                        price=Price(
                            price="149.99",
                            currency="USD",
                        ),
                    )
                ],
            )
        ]


def test_grounded_shopping_assessment():
    service = ShoppingService(
        interpreter=FakeInterpreter(),
        catalog=FakeCatalog(),
    )

    result = service.search(
        "Find ANC headphones under $200"
    )

    assert len(result.assessments) == 1

    assessment = result.assessments[0]

    assert assessment.feasibility == Feasibility.SATISFIED

    assert len(assessment.hard_constraints) == 2

    budget_claim = assessment.hard_constraints[0]
    anc_claim = assessment.hard_constraints[1]

    assert budget_claim.status == ClaimStatus.SUPPORTED
    assert anc_claim.status == ClaimStatus.SUPPORTED
    assert anc_claim.evidence_origin == EvidenceOrigin.CATALOG

    assert len(assessment.preferences) == 1
    assert assessment.preferences[0].status == ClaimStatus.UNKNOWN