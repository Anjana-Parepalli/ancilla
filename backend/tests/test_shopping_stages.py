from backend.app.domain.assessment import (
    ClaimStatus,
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
    def __init__(self):
        self.assessment_calls = 0

    def interpret(self, request):
        return ShoppingRequirements(
            search_query="wireless headphones",
            budget=200,
            currency="USD",
            hard_constraints=["Active noise cancellation"],
            preferences=[],
            clarification_needed=[],
        )

    def assess_catalog(self, requirements, products):
        self.assessment_calls += 1

        return CatalogAssessmentBatch(
            assessments=[
                CatalogProductAssessment(
                    product_id="product-1",
                    hard_constraints=[
                        CatalogClaim(
                            claim="Active noise cancellation",
                            status=ClaimStatus.SUPPORTED,
                            explanation="Listed in key features.",
                            evidence_fields=["key_features[0]"],
                        )
                    ],
                )
            ]
        )


class FakeCatalog:
    def search(self, query, limit=10, max_price=None):
        return [
            Product(
                id="product-1",
                title="Test Headphones",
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


def test_discover_does_not_assess_catalog():
    interpreter = FakeInterpreter()

    service = ShoppingService(
        interpreter=interpreter,
        catalog=FakeCatalog(),
    )

    result = service.discover(
        "Find ANC headphones under $200"
    )

    assert interpreter.assessment_calls == 0
    assert len(result.products) == 1
    assert result.assessments[0].feasibility == Feasibility.UNRESOLVED


def test_assess_merges_catalog_findings():
    interpreter = FakeInterpreter()

    service = ShoppingService(
        interpreter=interpreter,
        catalog=FakeCatalog(),
    )

    discovered = service.discover(
        "Find ANC headphones under $200"
    )

    assessed = service.assess(discovered)

    assert interpreter.assessment_calls == 1
    assert assessed.assessments[0].feasibility == Feasibility.SATISFIED

    # The preliminary result must remain unchanged.
    assert (
        discovered.assessments[0].feasibility
        == Feasibility.UNRESOLVED
    )


def test_search_runs_both_stages():
    interpreter = FakeInterpreter()

    service = ShoppingService(
        interpreter=interpreter,
        catalog=FakeCatalog(),
    )

    result = service.search(
        "Find ANC headphones under $200"
    )

    assert interpreter.assessment_calls == 1
    assert result.assessments[0].feasibility == Feasibility.SATISFIED