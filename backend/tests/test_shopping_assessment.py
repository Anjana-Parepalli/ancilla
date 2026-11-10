from backend.app.domain.assessment import Feasibility
from backend.app.domain.products import Offer, Price, Product
from backend.app.domain.requirements import ShoppingRequirements
from backend.app.services.shopping import ShoppingService


class FakeInterpreter:
    def interpret(self, request):
        return ShoppingRequirements(
            search_query="wireless headphones",
            budget=200,
            currency="USD",
            hard_constraints=[],
            preferences=[],
            clarification_needed=[],
        )

    def assess_catalog(self, requirements, products):
        raise AssertionError(
            "Catalog assessment should not be called "
            "when there are no textual requirements."
        )


class FakeCatalog:
    def search(self, query, limit=10, max_price=None):
        return [
            Product(
                id="product-1",
                title="Affordable Headphones",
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


def test_shopping_service_includes_assessments():
    service = ShoppingService(
        interpreter=FakeInterpreter(),
        catalog=FakeCatalog(),
    )

    result = service.search(
        "Find wireless headphones under $200"
    )

    assert len(result.products) == 1
    assert len(result.assessments) == 1

    assessment = result.assessments[0]

    assert assessment.product_id == result.products[0].id
    assert assessment.feasibility == Feasibility.SATISFIED