from backend.app.domain.assessment import (
    CandidateAssessment,
    ClaimAssessment,
    ClaimStatus,
    Feasibility,
)
from backend.app.domain.policy import investigation_candidates


def test_only_unresolved_claims_on_viable_candidates():
    assessments = [
        CandidateAssessment(
            product_id="A",
            feasibility=Feasibility.UNRESOLVED,
            explanation="Compatibility needs verification.",
            hard_constraints=[
                ClaimAssessment(
                    claim="iPhone compatibility",
                    status=ClaimStatus.UNKNOWN,
                    explanation="Not specified in catalog.",
                ),
                ClaimAssessment(
                    claim="Noise cancellation",
                    status=ClaimStatus.SUPPORTED,
                    explanation="Listed in product features.",
                ),
            ],
        ),
        CandidateAssessment(
            product_id="B",
            feasibility=Feasibility.VIOLATED,
            explanation="Over budget.",
            hard_constraints=[
                ClaimAssessment(
                    claim="iPhone compatibility",
                    status=ClaimStatus.UNKNOWN,
                    explanation="Not specified.",
                ),
            ],
        ),
    ]

    result = investigation_candidates(assessments)

    assert list(result) == ["A"]
    assert len(result["A"]) == 1
    assert result["A"][0].claim == "iPhone compatibility"
    assert result["A"][0].status == ClaimStatus.UNKNOWN