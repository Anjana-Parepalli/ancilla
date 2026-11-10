from backend.app.domain.assessment import (
    CandidateAssessment,
    ClaimAssessment,
    ClaimStatus,
    EvidenceOrigin,
    Feasibility,
)
from backend.app.domain.catalog_assessment import (
    CatalogClaim,
    CatalogProductAssessment,
)
from backend.app.domain.products import Product
from backend.app.services.catalog_assessment import (
    merge_catalog_assessment,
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