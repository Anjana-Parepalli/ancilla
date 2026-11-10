from backend.app.domain.assessment import (
    ClaimStatus,
    Feasibility,
)
from backend.app.domain.products import Offer, Price, Product
from backend.app.domain.requirements import ShoppingRequirements
from backend.app.services.assessment import assess_candidate


def make_requirements(
    budget=200,
    currency="USD",
    hard_constraints=None,
):
    return ShoppingRequirements(
        search_query="wireless headphones",
        budget=budget,
        currency=currency,
        hard_constraints=hard_constraints or [],
        preferences=[],
        clarification_needed=[],
    )


def make_product(prices):
    return Product(
        id="test-product",
        title="Test Headphones",
        offers=[
            Offer(
                url=f"https://example.com/{index}",
                domain="example.com",
                price=Price(
                    price=str(amount),
                    currency=currency,
                ),
            )
            for index, (amount, currency) in enumerate(prices)
        ],
    )


def test_product_within_budget():
    product = make_product([("149.99", "USD")])

    result = assess_candidate(
        product,
        make_requirements(),
    )

    assert result.feasibility == Feasibility.SATISFIED
    assert result.hard_constraints[0].status == ClaimStatus.SUPPORTED


def test_product_exceeds_budget():
    product = make_product([("249.99", "USD")])

    result = assess_candidate(
        product,
        make_requirements(),
    )

    assert result.feasibility == Feasibility.VIOLATED


def test_multiple_offers():
    product = make_product([
        ("249.99", "USD"),
        ("179.99", "USD"),
    ])

    result = assess_candidate(
        product,
        make_requirements(),
    )

    assert result.feasibility == Feasibility.SATISFIED


def test_currency_mismatch():
    product = make_product([("175", "EUR")])

    result = assess_candidate(
        product,
        make_requirements(),
    )

    assert result.feasibility == Feasibility.UNRESOLVED


def test_missing_price():
    product = make_product([])

    result = assess_candidate(
        product,
        make_requirements(),
    )

    assert result.feasibility == Feasibility.UNRESOLVED


def test_unknown_hard_constraint():
    product = make_product([("149.99", "USD")])

    requirements = make_requirements(
        hard_constraints=["Active noise cancellation"]
    )

    result = assess_candidate(product, requirements)

    assert result.feasibility == Feasibility.UNRESOLVED
    assert "Active noise cancellation" in result.important_unknowns


def test_over_budget_with_unknown_constraint():
    product = make_product([("249.99", "USD")])

    requirements = make_requirements(
        hard_constraints=["Active noise cancellation"]
    )

    result = assess_candidate(product, requirements)

    assert result.feasibility == Feasibility.VIOLATED


def test_no_budget_or_constraints():
    product = make_product([])

    requirements = make_requirements(
        budget=None,
        currency=None,
    )

    result = assess_candidate(product, requirements)

    assert result.feasibility == Feasibility.SATISFIED