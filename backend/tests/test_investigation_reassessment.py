import pytest

from backend.app.domain.assessment import (
    CandidateAssessment,
    ClaimAssessment,
    ClaimStatus,
    DecisionAction,
    EvidenceOrigin,
    ExternalEvidenceFinding,
    Feasibility,
    ProductMatch,
)
from backend.app.domain.policy import decide_live
from backend.app.domain.products import Product
from backend.app.domain.requirements import ShoppingRequirements
from backend.app.providers.kernel import RetrievedPage, SearchResult
from backend.app.services.investigation import InvestigationResult
from backend.app.services.shopping import (
    ShoppingResult,
    apply_investigation_result,
    build_investigation_context,
)

PRODUCT_ID = "laptop-test"
CLAIM = "Has at least 32 GB installed RAM"
SOURCE_URL = "https://example.com/products/laptop"


def make_shopping():
    product = Product.model_construct(
        id=PRODUCT_ID,
        title="Example Laptop",
        description="Configurable laptop",
        key_features=[],
        structured_attributes={},
    )

    requirements = ShoppingRequirements(
        search_query="laptop with 32 GB RAM",
        budget=1500,
        currency="USD",
        hard_constraints=[CLAIM],
        preferences=[],
        clarification_needed=[],
    )

    assessment = CandidateAssessment(
        product_id=PRODUCT_ID,
        feasibility=Feasibility.UNRESOLVED,
        hard_constraints=[
            ClaimAssessment(
                claim=CLAIM,
                status=ClaimStatus.UNKNOWN,
                explanation="Installed RAM is not specified.",
            )
        ],
        important_unknowns=[CLAIM],
        explanation="Mandatory requirement unresolved.",
    )

    shopping = ShoppingResult(
        requirements=requirements,
        products=[product],
        assessments=[assessment],
    )

    shopping.decision = decide_live(
        shopping.requirements,
        shopping.assessments,
        context=build_investigation_context(shopping),
    )

    assert shopping.decision.action == DecisionAction.INVESTIGATE

    return shopping


def make_investigation(
    status=ClaimStatus.SUPPORTED,
    product_match=ProductMatch.MATCH,
    outcome="assessed",
):
    page = RetrievedPage(
        url=SOURCE_URL,
        title="Example Laptop Specifications",
        text="Installed memory: 32 GB",
    )

    finding = ExternalEvidenceFinding(
        product_match=product_match,
        claim=CLAIM,
        status=status,
        evidence_excerpt=(
            "Installed memory: 32 GB"
            if status in {
                ClaimStatus.SUPPORTED,
                ClaimStatus.CONTRADICTED,
                ClaimStatus.CONFLICTING,
            }
            else None
        ),
        explanation="Manufacturer specification examined.",
    )

    return InvestigationResult(
        product_name="Example Laptop",
        claim=CLAIM,
        search_query="Example Laptop RAM specifications",
        source=SearchResult(
            title=page.title,
            url=SOURCE_URL,
        ),
        page=page,
        finding=finding,
        attempted_urls=[SOURCE_URL],
        outcome=outcome,
    )


def test_supported_evidence_changes_decision_to_recommend():
    original = make_shopping()

    updated = apply_investigation_result(
        original,
        PRODUCT_ID,
        CLAIM,
        make_investigation(),
        origin=EvidenceOrigin.MANUFACTURER,
    )

    assert original.decision.action == DecisionAction.INVESTIGATE
    assert original.investigations == []

    assert updated.decision.action == DecisionAction.RECOMMEND
    assert updated.decision.candidate_id == PRODUCT_ID

    assert updated.assessments[0].feasibility == Feasibility.SATISFIED
    assert updated.assessments[0].hard_constraints[0].status == (
        ClaimStatus.SUPPORTED
    )

    assert len(updated.investigations) == 1
    assert updated.investigations[0].decision_before.action == (
        DecisionAction.INVESTIGATE
    )
    assert updated.investigations[0].decision_after.action == (
        DecisionAction.RECOMMEND
    )


def test_contradicted_evidence_excludes_candidate():
    updated = apply_investigation_result(
        make_shopping(),
        PRODUCT_ID,
        CLAIM,
        make_investigation(status=ClaimStatus.CONTRADICTED),
        origin=EvidenceOrigin.MANUFACTURER,
    )

    assert updated.assessments[0].feasibility == Feasibility.VIOLATED
    assert updated.decision.action == DecisionAction.ABSTAIN


def test_insufficient_evidence_preserves_uncertainty():
    updated = apply_investigation_result(
        make_shopping(),
        PRODUCT_ID,
        CLAIM,
        make_investigation(status=ClaimStatus.INSUFFICIENT),
        origin=EvidenceOrigin.MANUFACTURER,
    )

    assert updated.assessments[0].feasibility == Feasibility.UNRESOLVED
    assert updated.decision.action == DecisionAction.ABSTAIN
    assert len(updated.investigations) == 1


def test_product_mismatch_cannot_resolve_claim():
    updated = apply_investigation_result(
        make_shopping(),
        PRODUCT_ID,
        CLAIM,
        make_investigation(
            status=ClaimStatus.UNKNOWN,
            product_match=ProductMatch.MISMATCH,
            outcome="product_identity_unresolved",
        ),
        origin=EvidenceOrigin.MANUFACTURER,
    )

    assert updated.assessments[0].feasibility == Feasibility.UNRESOLVED
    assert updated.decision.action == DecisionAction.ABSTAIN
    assert updated.investigations[0].product_match == "mismatch"


def test_failed_investigation_preserves_assessment():
    original = make_shopping()

    failed = InvestigationResult(
        product_name="Example Laptop",
        claim=CLAIM,
        search_query="Example Laptop RAM",
        attempted_urls=[SOURCE_URL],
        outcome="no_accessible_source",
    )

    updated = apply_investigation_result(
        original,
        PRODUCT_ID,
        CLAIM,
        failed,
        origin=EvidenceOrigin.NONE,
    )

    assert updated.assessments == original.assessments
    assert updated.decision.action == DecisionAction.ABSTAIN
    assert len(updated.investigations) == 1


def test_duplicate_investigation_rejected():
    original = make_shopping()

    first = apply_investigation_result(
        original,
        PRODUCT_ID,
        CLAIM,
        make_investigation(),
        origin=EvidenceOrigin.MANUFACTURER,
    )

    with pytest.raises(ValueError, match="already been attempted"):
        apply_investigation_result(
            first,
            PRODUCT_ID,
            CLAIM,
            make_investigation(),
            origin=EvidenceOrigin.MANUFACTURER,
        )


def test_unknown_product_rejected():
    with pytest.raises(ValueError, match="product does not exist"):
        apply_investigation_result(
            make_shopping(),
            "nonexistent-product",
            CLAIM,
            make_investigation(),
            origin=EvidenceOrigin.MANUFACTURER,
        )


def test_nonmandatory_claim_rejected():
    with pytest.raises(ValueError, match="not an unresolved mandatory"):
        apply_investigation_result(
            make_shopping(),
            PRODUCT_ID,
            "Supports touchscreen",
            make_investigation(),
            origin=EvidenceOrigin.MANUFACTURER,
        )