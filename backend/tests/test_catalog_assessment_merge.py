import pytest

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
from backend.app.services.catalog_assessment import (
    merge_catalog_assessment,
    merge_external_evidence,
    resolve_evidence_field,
    validate_catalog_claim,
)


def make_product():
    return Product(
        id="product-1",
        title="Wireless Headphones",
        key_features=["Active noise cancellation"],
        structured_attributes={"bluetooth": True},
    )


def test_resolves_existing_evidence():
    product = make_product()

    assert resolve_evidence_field(
        product, "key_features[0]"
    ) == "Active noise cancellation"


def test_rejects_nonexistent_evidence():
    product = make_product()

    assert resolve_evidence_field(
        product, "key_features[99]"
    ) is None


def test_rejects_price_reference():
    product = make_product()

    assert resolve_evidence_field(
        product, "offers[0].price"
    ) is None


def test_valid_catalog_claim():
    claim = CatalogClaim(
        claim="Active noise cancellation",
        status=ClaimStatus.SUPPORTED,
        explanation="Listed in key features.",
        evidence_fields=["key_features[0]"],
    )

    result = validate_catalog_claim(make_product(), claim)

    assert result.status == ClaimStatus.SUPPORTED
    assert result.evidence_origin == EvidenceOrigin.CATALOG


def test_invalid_evidence_becomes_insufficient():
    claim = CatalogClaim(
        claim="Active noise cancellation",
        status=ClaimStatus.SUPPORTED,
        explanation="Listed in catalog.",
        evidence_fields=["key_features[99]"],
    )

    result = validate_catalog_claim(make_product(), claim)

    assert result.status == ClaimStatus.INSUFFICIENT
    assert result.evidence_origin == EvidenceOrigin.NONE


def test_merge_preserves_budget_assessment():
    product = make_product()

    deterministic = CandidateAssessment(
        product_id="product-1",
        feasibility=Feasibility.UNRESOLVED,
        hard_constraints=[
            ClaimAssessment(
                claim="Price within 200 USD",
                status=ClaimStatus.SUPPORTED,
                explanation="Catalog offer is within budget.",
            ),
            ClaimAssessment(
                claim="Active noise cancellation",
                status=ClaimStatus.UNKNOWN,
                explanation="Not yet assessed.",
            ),
        ],
        important_unknowns=["Active noise cancellation"],
        explanation="Initial assessment.",
    )

    catalog = CatalogProductAssessment(
        product_id="product-1",
        hard_constraints=[
            CatalogClaim(
                claim="Active noise cancellation",
                status=ClaimStatus.SUPPORTED,
                explanation="Listed in key features.",
                evidence_fields=["key_features[0]"],
            )
        ],
    )

    result = merge_catalog_assessment(
        deterministic, catalog, product
    )

    assert result.feasibility == Feasibility.SATISFIED
    assert result.hard_constraints[0].status == ClaimStatus.SUPPORTED
    assert result.hard_constraints[1].status == ClaimStatus.SUPPORTED
    assert result.hard_constraints[1].evidence_origin == EvidenceOrigin.CATALOG
    assert result.important_unknowns == []


EXTERNAL_URL = "https://example.com/products/laptop-a"
RAM_CLAIM = "Has at least 32 GB installed RAM"


def make_external_candidate(
    status: ClaimStatus = ClaimStatus.UNKNOWN,
) -> CandidateAssessment:
    return CandidateAssessment(
        product_id="laptop-a",
        feasibility=(
            Feasibility.SATISFIED
            if status == ClaimStatus.SUPPORTED
            else Feasibility.VIOLATED
            if status == ClaimStatus.CONTRADICTED
            else Feasibility.UNRESOLVED
        ),
        hard_constraints=[
            ClaimAssessment(
                claim="Price within 1500 USD",
                status=ClaimStatus.SUPPORTED,
                explanation="Deterministic budget check.",
            ),
            ClaimAssessment(
                claim=RAM_CLAIM,
                status=status,
                explanation="Existing catalog assessment.",
                evidence_origin=EvidenceOrigin.CATALOG,
            ),
        ],
        preferences=[
            ClaimAssessment(
                claim="Lightweight",
                status=ClaimStatus.SUPPORTED,
                explanation="Catalog lists a low weight.",
                evidence_origin=EvidenceOrigin.CATALOG,
            )
        ],
        important_unknowns=(
            [RAM_CLAIM]
            if status not in {
                ClaimStatus.SUPPORTED,
                ClaimStatus.CONTRADICTED,
            }
            else []
        ),
        explanation="Existing candidate assessment.",
    )


def make_external_finding(
    status: ClaimStatus,
    product_match: ProductMatch = ProductMatch.MATCH,
    claim: str = RAM_CLAIM,
) -> ExternalEvidenceFinding:
    return ExternalEvidenceFinding(
        product_match=product_match,
        claim=claim,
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


@pytest.mark.parametrize(
    "existing_status,external_status,expected_status,expected_feasibility",
    [
        (
            ClaimStatus.UNKNOWN,
            ClaimStatus.SUPPORTED,
            ClaimStatus.SUPPORTED,
            Feasibility.SATISFIED,
        ),
        (
            ClaimStatus.UNKNOWN,
            ClaimStatus.CONTRADICTED,
            ClaimStatus.CONTRADICTED,
            Feasibility.VIOLATED,
        ),
        (
            ClaimStatus.SUPPORTED,
            ClaimStatus.CONTRADICTED,
            ClaimStatus.CONFLICTING,
            Feasibility.UNRESOLVED,
        ),
        (
            ClaimStatus.CONTRADICTED,
            ClaimStatus.SUPPORTED,
            ClaimStatus.CONFLICTING,
            Feasibility.UNRESOLVED,
        ),
        (
            ClaimStatus.UNKNOWN,
            ClaimStatus.INSUFFICIENT,
            ClaimStatus.UNKNOWN,
            Feasibility.UNRESOLVED,
        ),
    ],
)
def test_external_merge_status_transitions(
    existing_status,
    external_status,
    expected_status,
    expected_feasibility,
):
    original = make_external_candidate(existing_status)
    original_json = original.model_dump_json()

    finding = make_external_finding(external_status)

    merged = merge_external_evidence(
        assessment=original,
        finding=finding,
        source_url=EXTERNAL_URL,
        origin=EvidenceOrigin.MANUFACTURER,
    )

    assert merged.hard_constraints[1].status == expected_status
    assert merged.feasibility == expected_feasibility

    # The original candidate must remain unchanged.
    assert original.model_dump_json() == original_json

    # Unrelated deterministic and preference assessments survive.
    assert merged.hard_constraints[0] == original.hard_constraints[0]
    assert merged.preferences == original.preferences

    if external_status == ClaimStatus.INSUFFICIENT:
        assert merged.hard_constraints[1] == original.hard_constraints[1]
    else:
        assert EXTERNAL_URL in merged.hard_constraints[1].source_urls


def test_external_merge_rejects_product_mismatch():
    original = make_external_candidate()

    finding = make_external_finding(
        ClaimStatus.UNKNOWN,
        product_match=ProductMatch.MISMATCH,
    )

    merged = merge_external_evidence(
        original,
        finding,
        EXTERNAL_URL,
        EvidenceOrigin.MANUFACTURER,
    )

    assert merged == original
    assert merged is not original


def test_external_merge_rejects_unexpected_claim():
    original = make_external_candidate()

    finding = make_external_finding(
        ClaimStatus.SUPPORTED,
        claim="Supports satellite connectivity",
    )

    with pytest.raises(ValueError, match="mandatory requirement"):
        merge_external_evidence(
            original,
            finding,
            EXTERNAL_URL,
            EvidenceOrigin.MANUFACTURER,
        )


def test_external_merge_tracks_remaining_unknowns():
    original = make_external_candidate()

    original.hard_constraints.append(
        ClaimAssessment(
            claim="Supports Wi-Fi 6E",
            status=ClaimStatus.UNKNOWN,
            explanation="Wi-Fi specification unavailable.",
        )
    )
    original.important_unknowns.append("Supports Wi-Fi 6E")

    merged = merge_external_evidence(
        original,
        make_external_finding(ClaimStatus.SUPPORTED),
        EXTERNAL_URL,
        EvidenceOrigin.MANUFACTURER,
    )

    assert merged.feasibility == Feasibility.UNRESOLVED
    assert merged.important_unknowns == ["Supports Wi-Fi 6E"]


def test_external_merge_preserves_conflicting_evidence():
    original = make_external_candidate(ClaimStatus.SUPPORTED)
    original.hard_constraints[1].source_urls = [
        "https://example.com/catalog-source"
    ]

    merged = merge_external_evidence(
        original,
        make_external_finding(ClaimStatus.CONTRADICTED),
        EXTERNAL_URL,
        EvidenceOrigin.MANUFACTURER,
    )

    claim = merged.hard_constraints[1]

    assert claim.status == ClaimStatus.CONFLICTING
    assert claim.source_urls == [
        "https://example.com/catalog-source",
        EXTERNAL_URL,
    ]
    assert "Existing catalog assessment" in claim.explanation
    assert "Manufacturer specification examined" in claim.explanation

def test_external_merge_rejects_unexpected_claim_even_on_mismatch():
    original = make_external_candidate()

    finding = make_external_finding(
        ClaimStatus.UNKNOWN,
        product_match=ProductMatch.MISMATCH,
        claim="Supports satellite connectivity",
    )

    with pytest.raises(ValueError, match="mandatory requirement"):
        merge_external_evidence(
            original,
            finding,
            EXTERNAL_URL,
            EvidenceOrigin.MANUFACTURER,
        )