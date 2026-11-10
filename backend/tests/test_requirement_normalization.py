import pytest

from backend.app.domain.requirements import ShoppingRequirements


def make_requirements(constraints):
    return ShoppingRequirements(
        search_query="wireless headphones",
        budget=200,
        currency="USD",
        hard_constraints=constraints,
        preferences=[],
        clarification_needed=[],
    )


@pytest.mark.parametrize(
    "constraint",
    [
        "under $200",
        "below $200",
        "less than $200",
        "up to $200",
        "at most $200",
        "under 200 USD",
    ],
)
def test_duplicate_budget_removed(constraint):
    requirements = make_requirements([constraint])

    assert requirements.hard_constraints == []


def test_other_constraints_preserved():
    requirements = make_requirements([
        "under $200",
        "at least 16 GB RAM",
        "active noise cancellation",
    ])

    assert requirements.hard_constraints == [
        "at least 16 GB RAM",
        "active noise cancellation",
    ]


def test_compound_constraint_preserved():
    requirements = make_requirements([
        "under $200 with active noise cancellation"
    ])

    assert requirements.hard_constraints == [
        "under $200 with active noise cancellation"
    ]


def test_no_budget_preserves_constraints():
    requirements = ShoppingRequirements(
        search_query="wireless headphones",
        budget=None,
        currency=None,
        hard_constraints=["under $200"],
        preferences=[],
        clarification_needed=[],
    )

    assert requirements.hard_constraints == ["under $200"]