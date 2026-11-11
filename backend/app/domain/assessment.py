from enum import StrEnum

from pydantic import BaseModel, Field


class ClaimStatus(StrEnum):
    SUPPORTED = "supported"
    CONTRADICTED = "contradicted"
    CONFLICTING = "conflicting"
    UNKNOWN = "unknown"
    INSUFFICIENT = "insufficient_evidence"


class EvidenceOrigin(StrEnum):
    CATALOG = "catalog"
    MANUFACTURER = "manufacturer"
    RETAILER = "retailer"
    INDEPENDENT = "independent"
    NONE = "none"


class Feasibility(StrEnum):
    SATISFIED = "satisfied"
    VIOLATED = "violated"
    UNRESOLVED = "unresolved"


class ClaimAssessment(BaseModel):
    """Assessment of a product claim against available evidence."""

    claim: str
    status: ClaimStatus
    explanation: str
    source_urls: list[str] = Field(default_factory=list)
    evidence_origin: EvidenceOrigin = EvidenceOrigin.NONE


class ProductMatch(StrEnum):
    MATCH = "match"
    MISMATCH = "mismatch"
    UNCERTAIN = "uncertain"


class ExternalEvidenceFinding(BaseModel):
    """Model interpretation of one retrieved external source."""

    product_match: ProductMatch
    claim: str
    status: ClaimStatus
    evidence_excerpt: str | None = None
    explanation: str


class CandidateAssessment(BaseModel):
    """Assessment of one candidate against shopping requirements."""

    product_id: str
    feasibility: Feasibility

    hard_constraints: list[ClaimAssessment] = Field(
        default_factory=list
    )

    preferences: list[ClaimAssessment] = Field(
        default_factory=list
    )

    important_unknowns: list[str] = Field(
        default_factory=list
    )

    explanation: str

class DecisionAction(StrEnum):
    RECOMMEND = "recommend"
    ASK = "ask"
    INVESTIGATE = "investigate"
    ABSTAIN = "abstain"

class ShoppingDecision(BaseModel):
    """An explainable decision produced by Ancilla's policy."""

    action: DecisionAction
    reason: str

    candidate_id: str | None = None

    relevant_unknowns: list[str] = Field(
        default_factory=list
    )

    question: str | None = None
    investigation_target: str | None = None

def screen_candidates(
    assessments: list[CandidateAssessment],
) -> tuple[list[CandidateAssessment], list[CandidateAssessment]]:
    """
    Separate candidates with confirmed hard-constraint
    violations from candidates still worth considering.

    Unresolved candidates are retained.
    """

    viable = []
    excluded = []

    for assessment in assessments:
        if assessment.feasibility == Feasibility.VIOLATED:
            excluded.append(assessment)
        else:
            viable.append(assessment)

    return viable, excluded