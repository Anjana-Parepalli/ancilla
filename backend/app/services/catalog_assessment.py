import logging
import re
from typing import Any

from backend.app.domain.assessment import (
    CandidateAssessment,
    ClaimAssessment,
    ClaimStatus,
    EvidenceOrigin,
    ExternalEvidenceFinding,
    Feasibility,
    ProductMatch,
)
from backend.app.domain.catalog_assessment import (
    CatalogClaim,
    CatalogProductAssessment,
)
from backend.app.domain.products import Product

logger = logging.getLogger(__name__)

FIELD_PATTERN = re.compile(
    r"^(description|title|key_features\[\d+\]|"
    r"structured_attributes(?:\.[A-Za-z0-9_-]+)*)$"
)


def resolve_evidence_field(
    product: Product,
    path: str,
) -> Any | None:
    """Resolve an allowed reference to catalog data."""

    if not FIELD_PATTERN.fullmatch(path):
        return None

    if path == "title":
        return product.title

    if path == "description":
        return product.description

    if path.startswith("key_features["):
        index = int(path[len("key_features["):-1])

        if index >= len(product.key_features):
            return None

        return product.key_features[index]

    value: Any = product.structured_attributes

    for key in path.split(".")[1:]:
        if not isinstance(value, dict) or key not in value:
            return None

        value = value[key]

    return value


def validate_catalog_claim(
    product: Product,
    claim: CatalogClaim,
) -> ClaimAssessment:
    """Validate references before accepting catalog findings."""

    evidence_required = claim.status in {
        ClaimStatus.SUPPORTED,
        ClaimStatus.CONTRADICTED,
        ClaimStatus.CONFLICTING,
    }

    valid_fields = []

    for path in claim.evidence_fields:
        value = resolve_evidence_field(product, path)

        if value is not None and value != "" and value != []:
            valid_fields.append(path)

    if evidence_required and (
        not valid_fields
        or len(valid_fields) != len(claim.evidence_fields)
    ):
        logger.warning(
            "Catalog evidence validation failed: "
            "product_id=%s claim=%s referenced=%s valid=%s",
            product.id,
            claim.claim,
            claim.evidence_fields,
            valid_fields,
        )
                
        return ClaimAssessment(
            claim=claim.claim,
            status=ClaimStatus.INSUFFICIENT,
            explanation=(
                "Some catalog evidence references could not "
                "be validated. This claim remains unresolved."
            ),
            evidence_origin=EvidenceOrigin.NONE,
        )

    if not evidence_required:
        return ClaimAssessment(
            claim=claim.claim,
            status=claim.status,
            explanation=claim.explanation,
            evidence_origin=EvidenceOrigin.NONE,
        )

    return ClaimAssessment(
        claim=claim.claim,
        status=claim.status,
        explanation=claim.explanation,
        evidence_origin=EvidenceOrigin.CATALOG,
    )


def merge_catalog_assessment(
    deterministic: CandidateAssessment,
    catalog: CatalogProductAssessment,
    product: Product,
) -> CandidateAssessment:
    """Combine deterministic checks with catalog claim findings."""

    if deterministic.product_id != product.id:
        raise ValueError("Deterministic product ID mismatch")

    if catalog.product_id != product.id:
        raise ValueError("Catalog product ID mismatch")

    hard_constraints = list(deterministic.hard_constraints)

    # Replace only matching unresolved textual constraints.
    for catalog_claim in catalog.hard_constraints:
        validated = validate_catalog_claim(product, catalog_claim)

        for index, existing in enumerate(hard_constraints):
            if (
                existing.claim == validated.claim
                and existing.status in {
                    ClaimStatus.UNKNOWN,
                    ClaimStatus.INSUFFICIENT,
                }
            ):
                hard_constraints[index] = validated
                break

    preferences = [
        validate_catalog_claim(product, claim)
        for claim in catalog.preferences
    ]

    statuses = [claim.status for claim in hard_constraints]

    if ClaimStatus.CONTRADICTED in statuses:
        feasibility = Feasibility.VIOLATED
    elif statuses and all(
        status == ClaimStatus.SUPPORTED
        for status in statuses
    ):
        feasibility = Feasibility.SATISFIED
    else:
        feasibility = Feasibility.UNRESOLVED

    important_unknowns = [
        claim.claim
        for claim in hard_constraints
        if claim.status in {
            ClaimStatus.UNKNOWN,
            ClaimStatus.INSUFFICIENT,
            ClaimStatus.CONFLICTING,
        }
    ]

    return CandidateAssessment(
        product_id=product.id,
        feasibility=feasibility,
        hard_constraints=hard_constraints,
        preferences=preferences,
        important_unknowns=important_unknowns,
        explanation=(
            "Deterministic checks combined with catalog-based "
            "claim interpretation. Catalog claims have not been "
            "independently verified."
        ),
    )


def merge_external_evidence(
    assessment: CandidateAssessment,
    finding: ExternalEvidenceFinding,
    source_url: str,
    origin: EvidenceOrigin,
) -> CandidateAssessment:
    """Merge one validated external finding into a mandatory claim."""

    if not any(
        claim.claim == finding.claim
        for claim in assessment.hard_constraints
    ):
        raise ValueError(
            "External evidence claim does not match a mandatory requirement"
        )

    if finding.product_match != ProductMatch.MATCH:
        return assessment.model_copy(deep=True)

    updated = assessment.model_copy(deep=True)

    for index, existing in enumerate(updated.hard_constraints):
        if existing.claim != finding.claim:
            continue

        if finding.status in {
            ClaimStatus.UNKNOWN,
            ClaimStatus.INSUFFICIENT,
        }:
            return updated

        if finding.status == ClaimStatus.CONFLICTING:
            new_status = ClaimStatus.CONFLICTING
        elif existing.status in {
            ClaimStatus.UNKNOWN,
            ClaimStatus.INSUFFICIENT,
        }:
            new_status = finding.status
        elif existing.status == finding.status:
            new_status = existing.status
        else:
            new_status = ClaimStatus.CONFLICTING

        updated.hard_constraints[index] = ClaimAssessment(
            claim=existing.claim,
            status=new_status,
            explanation=(
                f"Previous assessment: {existing.explanation} "
                f"External evidence: {finding.explanation}"
            ),
            source_urls=list(
                dict.fromkeys(
                    [*existing.source_urls, source_url]
                )
            ),
            evidence_origin=origin,
        )
        break
    else:
        raise ValueError(
            "External evidence claim does not match a mandatory requirement"
        )

    statuses = [
        claim.status
        for claim in updated.hard_constraints
    ]

    if ClaimStatus.CONTRADICTED in statuses:
        updated.feasibility = Feasibility.VIOLATED
    elif all(
        status == ClaimStatus.SUPPORTED
        for status in statuses
    ):
        updated.feasibility = Feasibility.SATISFIED
    else:
        updated.feasibility = Feasibility.UNRESOLVED

    updated.important_unknowns = [
        claim.claim
        for claim in updated.hard_constraints
        if claim.status in {
            ClaimStatus.UNKNOWN,
            ClaimStatus.INSUFFICIENT,
            ClaimStatus.CONFLICTING,
        }
    ]

    updated.explanation = (
        "Assessment updated using external evidence. "
        "Original catalog assessment explanations are retained."
    )

    return updated