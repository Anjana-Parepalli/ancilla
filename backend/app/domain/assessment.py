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