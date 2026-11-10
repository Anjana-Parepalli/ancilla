from pydantic import BaseModel, Field

from backend.app.domain.assessment import ClaimStatus


class CatalogClaim(BaseModel):
    claim: str
    status: ClaimStatus
    explanation: str
    evidence_fields: list[str] = Field(default_factory=list)


class CatalogProductAssessment(BaseModel):
    product_id: str
    hard_constraints: list[CatalogClaim] = Field(default_factory=list)
    preferences: list[CatalogClaim] = Field(default_factory=list)


class CatalogAssessmentBatch(BaseModel):
    assessments: list[CatalogProductAssessment] = Field(
        default_factory=list
    )