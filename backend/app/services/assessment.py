from decimal import Decimal

from backend.app.domain.assessment import (
    CandidateAssessment,
    ClaimAssessment,
    ClaimStatus,
    Feasibility,
)
from backend.app.domain.products import Product
from backend.app.domain.requirements import ShoppingRequirements


def assess_candidate(
    product: Product,
    requirements: ShoppingRequirements,
) -> CandidateAssessment:
    """Conservatively assess a product using catalog data."""

    hard_constraints = []
    important_unknowns = []

    budget_status = None

    if requirements.budget is not None:
        budget = Decimal(str(requirements.budget))
        currency = requirements.currency

        claim = f"Price within {budget} {currency or 'unknown currency'}"

        if currency is None:
            budget_status = ClaimStatus.UNKNOWN
            explanation = "The budget currency is unknown."

        elif not product.offers:
            budget_status = ClaimStatus.UNKNOWN
            explanation = "No retailer offers are available."

        else:
            matching_offers = [
                offer
                for offer in product.offers
                if offer.price.currency.upper() == currency.upper()
            ]

            affordable = [
                offer
                for offer in matching_offers
                if offer.price.price <= budget
            ]

            if affordable:
                budget_status = ClaimStatus.SUPPORTED
                explanation = (
                    "At least one catalog offer is within budget."
                )

            elif len(matching_offers) == len(product.offers):
                budget_status = ClaimStatus.CONTRADICTED
                explanation = (
                    "All listed offers exceed the budget."
                )

            else:
                budget_status = ClaimStatus.UNKNOWN
                explanation = (
                    "No matching-currency offer is within budget; "
                    "other currencies cannot be compared."
                )

        hard_constraints.append(
            ClaimAssessment(
                claim=claim,
                status=budget_status,
                explanation=explanation,
            )
        )

        if budget_status == ClaimStatus.UNKNOWN:
            important_unknowns.append(claim)

    # Other hard constraints require product-specific assessment.
    # Do not infer satisfaction from marketing descriptions.
    for constraint in requirements.hard_constraints:
        hard_constraints.append(
            ClaimAssessment(
                claim=constraint,
                status=ClaimStatus.UNKNOWN,
                explanation=(
                    "This requirement has not yet been assessed "
                    "against sufficient product evidence."
                ),
            )
        )
        important_unknowns.append(constraint)

    preferences = [
        ClaimAssessment(
            claim=preference,
            status=ClaimStatus.UNKNOWN,
            explanation="Preference not yet evaluated.",
        )
        for preference in requirements.preferences
    ]

    statuses = [item.status for item in hard_constraints]

    if ClaimStatus.CONTRADICTED in statuses:
        feasibility = Feasibility.VIOLATED

    elif not statuses or all(
        status == ClaimStatus.SUPPORTED
        for status in statuses
    ):
        feasibility = Feasibility.SATISFIED

    else:
        feasibility = Feasibility.UNRESOLVED

    return CandidateAssessment(
        product_id=product.id,
        feasibility=feasibility,
        hard_constraints=hard_constraints,
        preferences=preferences,
        important_unknowns=important_unknowns,
        explanation=(
            "Assessment based on available catalog data. "
            "Independent verification has not been performed."
        ),
    )