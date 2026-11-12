from backend.app.domain.assessment import (
    CandidateAssessment,
    ClaimAssessment,
    ClaimStatus,
    Feasibility,
)
from backend.app.domain.policy import identify_material_unknowns


def make_claim(
    name: str,
    status: ClaimStatus,
) -> ClaimAssessment:
    return ClaimAssessment(
        claim=name,
        status=status,
        explanation="Test evidence",
    )


def test_identifies_unresolved_hard_constraints():
    candidate = CandidateAssessment(
        explanation="Test candidate assessment",
        product_id="A",
        feasibility=Feasibility.UNRESOLVED,
        hard_constraints=[
            make_claim(
                "iPhone compatibility",
                ClaimStatus.UNKNOWN,
            ),
            make_claim(
                "Active noise cancellation",
                ClaimStatus.SUPPORTED,
            ),
        ],
    )

    result = identify_material_unknowns([candidate])

    assert result == {
        "A": ["iPhone compatibility"]
    }


def test_ignores_unresolved_preferences():
    candidate = CandidateAssessment(
        explanation="Test candidate assessment",
        product_id="B",
        feasibility=Feasibility.SATISFIED,
        preferences=[
            make_claim(
                "Premium carrying case",
                ClaimStatus.UNKNOWN,
            ),
        ],
    )

    result = identify_material_unknowns([candidate])

    assert result == {}


def test_excludes_violated_candidates():
    candidate = CandidateAssessment(
        explanation="Test candidate assessment",
        product_id="C",
        feasibility=Feasibility.VIOLATED,
        hard_constraints=[
            make_claim(
                "Device compatibility",
                ClaimStatus.UNKNOWN,
            ),
        ],
    )

    result = identify_material_unknowns([candidate])

    assert result == {}


def test_identifies_conflicting_evidence():
    candidate = CandidateAssessment(
        explanation="Test candidate assessment",
        product_id="D",
        feasibility=Feasibility.UNRESOLVED,
        hard_constraints=[
            make_claim(
                "Water resistance",
                ClaimStatus.CONFLICTING,
            ),
        ],
    )

    result = identify_material_unknowns([candidate])

    assert result == {
        "D": ["Water resistance"]
    }