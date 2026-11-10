import pytest
from pydantic import ValidationError

from backend.app.domain.assessment import (
    CandidateAssessment,
    ClaimAssessment,
    ClaimStatus,
    EvidenceOrigin,
    Feasibility,
)


def test_claim_assessment():
    assessment = ClaimAssessment(
        claim="Supports active noise cancellation",
        status=ClaimStatus.INSUFFICIENT,
        explanation="Only a catalog claim is available.",
    )

    assert assessment.status == ClaimStatus.INSUFFICIENT
    assert assessment.source_urls == []


def test_candidate_assessment():
    assessment = CandidateAssessment(
        product_id="channel3-product-123",
        feasibility=Feasibility.UNRESOLVED,
        important_unknowns=[
            "Active noise cancellation is not independently verified"
        ],
        explanation="A mandatory requirement remains unresolved.",
    )

    assert assessment.feasibility == Feasibility.UNRESOLVED
    assert len(assessment.important_unknowns) == 1


def test_invalid_claim_status():
    with pytest.raises(ValidationError):
        ClaimAssessment(
            claim="Supports Bluetooth",
            status="definitely_true",
            explanation="Invalid status.",
        )

def test_catalog_evidence_origin():
    assessment = ClaimAssessment(
        claim="Supports active noise cancellation",
        status=ClaimStatus.SUPPORTED,
        explanation="The catalog explicitly lists ANC.",
        evidence_origin=EvidenceOrigin.CATALOG,
    )

    assert assessment.evidence_origin == EvidenceOrigin.CATALOG


def test_unknown_claim_has_no_evidence_origin():
    assessment = ClaimAssessment(
        claim="Comfortable for extended use",
        status=ClaimStatus.UNKNOWN,
        explanation="No relevant evidence available.",
    )

    assert assessment.evidence_origin == EvidenceOrigin.NONE