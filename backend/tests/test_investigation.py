from datetime import UTC, datetime
from unittest.mock import AsyncMock, Mock

import pytest
from google.genai.errors import ClientError, ServerError

from backend.app.domain.assessment import (
    ClaimStatus,
    EvidenceOrigin,
    ExternalEvidenceFinding,
    ProductMatch,
)
from backend.app.domain.products import Offer, Price, Product
from backend.app.providers.kernel import RetrievedPage, SearchResult
from backend.app.services.investigation import (
    InvestigationService,
    classify_investigation_failure,
    classify_source_origin,
)

PRODUCT = "Cubitt Power Headphones"
CLAIM = "Supports active noise cancellation"

OFFICIAL_URL = "https://cubittofficial.com/products/power-headphones"
BLOCKED_URL = "https://www.staples.com/example-product"


def make_service(sources, pages=None, errors=None):
    """Build an investigation service with mocked providers."""
    search = AsyncMock()
    browser = AsyncMock()

    search.search.return_value = sources

    pages = pages or {}
    errors = errors or {}

    async def retrieve(url):
        if url in errors:
            raise errors[url]
        return pages[url]

    browser.retrieve.side_effect = retrieve

    return InvestigationService(search, browser), search, browser


@pytest.mark.asyncio
async def test_retrieves_first_accessible_source():
    source = SearchResult(
        title="Cubitt Power Headphones",
        url=OFFICIAL_URL,
        snippet="Hybrid active noise cancellation",
    )

    page = RetrievedPage(
        url=OFFICIAL_URL,
        title="Cubitt Power Headphones",
        text="Hybrid active noise cancellation and 60-hour battery life.",
        retrieved_at=datetime.now(UTC),
    )

    service, search, browser = make_service(
        sources=[source],
        pages={OFFICIAL_URL: page},
    )

    result = await service.investigate(PRODUCT, CLAIM)

    assert result.outcome == "retrieved"
    assert result.source == source
    assert result.page == page
    assert result.attempted_urls == [OFFICIAL_URL]

    search.search.assert_awaited_once_with(
        f'"{PRODUCT}" {CLAIM} specifications',
        max_results=5,
    )
    browser.retrieve.assert_awaited_once_with(OFFICIAL_URL)


@pytest.mark.asyncio
async def test_falls_back_after_inaccessible_source():
    blocked = SearchResult(
        title="Staples product listing",
        url=BLOCKED_URL,
    )

    official = SearchResult(
        title="Official Cubitt headphones",
        url=OFFICIAL_URL,
    )

    page = RetrievedPage(
        url=OFFICIAL_URL,
        title="Cubitt Power Headphones",
        text="Hybrid active noise cancellation.",
    )

    service, _, browser = make_service(
        sources=[blocked, official],
        pages={OFFICIAL_URL: page},
        errors={
            BLOCKED_URL: RuntimeError("HTTP 403"),
        },
    )

    result = await service.investigate(PRODUCT, CLAIM)

    assert result.outcome == "retrieved"
    assert result.source == official
    assert result.attempted_urls == [
        BLOCKED_URL,
        OFFICIAL_URL,
    ]
    assert browser.retrieve.await_count == 2


@pytest.mark.asyncio
async def test_no_search_results():
    service, _, browser = make_service(sources=[])

    result = await service.investigate(PRODUCT, CLAIM)

    assert result.outcome == "no_accessible_source"
    assert result.page is None
    assert result.source is None
    assert result.attempted_urls == []

    browser.retrieve.assert_not_awaited()


@pytest.mark.asyncio
async def test_rejects_invalid_source_urls():
    sources = [
        SearchResult(
            title="Local address",
            url="http://127.0.0.1/private",
        ),
        SearchResult(
            title="Embedded credentials",
            url="https://user:pass@example.com",
        ),
        SearchResult(
            title="Nonstandard port",
            url="https://example.com:8080/product",
        ),
    ]

    service, _, browser = make_service(sources=sources)

    result = await service.investigate(PRODUCT, CLAIM)

    assert result.outcome == "no_accessible_source"
    assert result.attempted_urls == []

    browser.retrieve.assert_not_awaited()


@pytest.mark.asyncio
async def test_all_sources_inaccessible():
    source = SearchResult(
        title="Blocked product page",
        url=BLOCKED_URL,
    )

    service, _, browser = make_service(
        sources=[source],
        errors={
            BLOCKED_URL: RuntimeError("HTTP 403"),
        },
    )

    result = await service.investigate(PRODUCT, CLAIM)

    assert result.outcome == "no_accessible_source"
    assert result.attempted_urls == [BLOCKED_URL]
    assert result.page is None

    browser.retrieve.assert_awaited_once()


@pytest.mark.asyncio
async def test_rejects_empty_product_or_claim():
    service, search, browser = make_service(sources=[])

    with pytest.raises(ValueError):
        await service.investigate("", CLAIM)

    with pytest.raises(ValueError):
        await service.investigate(PRODUCT, " ")

    search.search.assert_not_awaited()
    browser.retrieve.assert_not_awaited()


def make_assessed_service(
    finding: ExternalEvidenceFinding,
):
    """Create an investigation service with mocked providers."""

    source = SearchResult(
        title="Cubitt Power Headphones",
        url=OFFICIAL_URL,
    )

    page = RetrievedPage(
        url=OFFICIAL_URL,
        title="Cubitt Power Headphones",
        text=(
            "Cubitt Power Headphones. "
            "Hybrid active noise cancellation."
        ),
    )

    service, search, browser = make_service(
        sources=[source],
        pages={OFFICIAL_URL: page},
    )

    assessor = Mock()
    assessor.assess_external_evidence.return_value = finding
    service.evidence_assessor = assessor

    product = Product.model_construct(
        id="cubitt-test",
        title=PRODUCT,
        description="Wireless headphones",
        key_features=[],
        structured_attributes={},
    )

    return service, product, assessor


@pytest.mark.asyncio
async def test_assessed_investigation_supported():
    finding = ExternalEvidenceFinding(
        product_match=ProductMatch.MATCH,
        claim=CLAIM,
        status=ClaimStatus.SUPPORTED,
        evidence_excerpt="Hybrid active noise cancellation.",
        explanation="Manufacturer explicitly lists hybrid ANC.",
    )

    service, product, assessor = make_assessed_service(finding)

    result = await service.investigate_and_assess(
        product,
        CLAIM,
    )

    assert result.outcome == "assessed"
    assert result.finding == finding
    assert result.page is not None

    assessor.assess_external_evidence.assert_called_once_with(
        product=product,
        claim=CLAIM,
        page=result.page,
    )


@pytest.mark.asyncio
async def test_assessed_investigation_unresolved():
    finding = ExternalEvidenceFinding(
        product_match=ProductMatch.MATCH,
        claim=CLAIM,
        status=ClaimStatus.INSUFFICIENT,
        evidence_excerpt=None,
        explanation="Source does not establish the claim.",
    )

    service, product, _ = make_assessed_service(finding)

    result = await service.investigate_and_assess(
        product,
        CLAIM,
    )

    assert result.outcome == "claim_unresolved"
    assert result.finding.status == ClaimStatus.INSUFFICIENT


@pytest.mark.asyncio
async def test_assessed_investigation_wrong_product():
    finding = ExternalEvidenceFinding(
        product_match=ProductMatch.MISMATCH,
        claim=CLAIM,
        status=ClaimStatus.UNKNOWN,
        evidence_excerpt=None,
        explanation="Source describes a different model.",
    )

    service, product, _ = make_assessed_service(finding)

    result = await service.investigate_and_assess(
        product,
        CLAIM,
    )

    assert result.outcome == "product_identity_unresolved"
    assert result.finding.product_match == ProductMatch.MISMATCH


@pytest.mark.asyncio
async def test_assessed_investigation_requires_assessor():
    service, _, _ = make_service(sources=[])

    product = Product.model_construct(
        id="cubitt-test",
        title=PRODUCT,
        description="Wireless headphones",
        key_features=[],
        structured_attributes={},
    )

    with pytest.raises(
        RuntimeError,
        match="assessor is not configured",
    ):
        await service.investigate_and_assess(
            product,
            CLAIM,
        )


@pytest.mark.asyncio
async def test_matching_unresolved_source_is_not_overwritten():
    first_url = "https://example.com/laptop-a"
    second_url = "https://example.com/laptop-b"

    first_source = SearchResult(
        title="Laptop A specifications",
        url=first_url,
    )

    second_source = SearchResult(
        title="Laptop B specifications",
        url=second_url,
    )

    first_page = RetrievedPage(
        url=first_url,
        title="Laptop A specifications",
        text="Laptop A with configurable memory.",
    )

    second_page = RetrievedPage(
        url=second_url,
        title="Laptop B specifications",
        text="Laptop B with 16 GB RAM.",
    )

    service, _, browser = make_service(
        sources=[first_source, second_source],
        pages={
            first_url: first_page,
            second_url: second_page,
        },
    )

    assessor = Mock()

    assessor.assess_external_evidence.side_effect = [
        ExternalEvidenceFinding(
            product_match=ProductMatch.MATCH,
            claim="Has at least 32 GB installed RAM",
            status=ClaimStatus.INSUFFICIENT,
            evidence_excerpt=None,
            explanation="Installed RAM is not specified.",
        ),
        ExternalEvidenceFinding(
            product_match=ProductMatch.MISMATCH,
            claim="Has at least 32 GB installed RAM",
            status=ClaimStatus.UNKNOWN,
            evidence_excerpt=None,
            explanation="This is a different laptop.",
        ),
    ]

    service.evidence_assessor = assessor

    product = Product.model_construct(
        id="laptop-a",
        title="Laptop A",
        description="Configurable laptop",
        key_features=[],
        structured_attributes={},
    )

    result = await service.investigate_and_assess(
        product,
        "Has at least 32 GB installed RAM",
    )

    assert result.outcome == "claim_unresolved"
    assert result.source == first_source
    assert result.page == first_page
    assert result.finding.product_match == ProductMatch.MATCH
    assert result.finding.status == ClaimStatus.INSUFFICIENT

    assert result.attempted_urls == [
        first_url,
        second_url,
    ]

    assert browser.retrieve.await_count == 2
    assert assessor.assess_external_evidence.call_count == 2


def make_product_with_offer():
    return Product.model_construct(
        id="laptop-test",
        title="Example Laptop",
        description="Laptop with configurable memory",
        key_features=[],
        structured_attributes={},
        offers=[
            Offer(
                url="https://store.example.com/products/laptop",
                domain="store.example.com",
                price=Price(price="999", currency="USD"),
            )
        ],
    )


@pytest.mark.parametrize(
    "source_url,expected",
    [
        (
            "https://store.example.com/specifications",
            EvidenceOrigin.RETAILER,
        ),
        (
            "https://STORE.EXAMPLE.COM/specifications",
            EvidenceOrigin.RETAILER,
        ),
        (
            "https://store.example.com:443/specifications",
            EvidenceOrigin.RETAILER,
        ),
        (
            "https://store.example.com.attacker.test/specifications",
            EvidenceOrigin.NONE,
        ),
        (
            "https://other.example.com/specifications",
            EvidenceOrigin.NONE,
        ),
        (
            "https://sub.store.example.com/specifications",
            EvidenceOrigin.NONE,
        ),
        (
            "http://store.example.com/specifications",
            EvidenceOrigin.NONE,
        ),
        (
            "https://user:pass@store.example.com/specifications",
            EvidenceOrigin.NONE,
        ),
        (
            "https://store.example.com:8080/specifications",
            EvidenceOrigin.NONE,
        ),
    ],
)
def test_classify_source_origin(source_url, expected):
    product = make_product_with_offer()

    assert classify_source_origin(product, source_url) == expected


def test_unknown_manufacturer_domain_is_not_assumed():
    product = make_product_with_offer()

    assert classify_source_origin(
        product,
        "https://example-laptop-official.com/specifications",
    ) == EvidenceOrigin.NONE


def test_no_catalog_offers_means_unknown_provenance():
    product = make_product_with_offer()
    product.offers = []

    assert classify_source_origin(
        product,
        "https://store.example.com/specifications",
    ) == EvidenceOrigin.NONE


@pytest.mark.parametrize(
    "error,expected",
    [
        (
            ServerError(
                503,
                {"error": {"message": "Unavailable"}},
            ),
            "transient_provider_failure",
        ),
        (
            ServerError(
                504,
                {"error": {"message": "Deadline exceeded"}},
            ),
            "transient_provider_failure",
        ),
        (
            ClientError(
                429,
                {"error": {"message": "Rate limited"}},
            ),
            "rate_limited",
        ),
        (
            ClientError(
                401,
                {"error": {"message": "Unauthorized"}},
            ),
            "provider_authentication_failure",
        ),
        (
            TimeoutError("Request timed out"),
            "transient_network_failure",
        ),
        (
            ValueError("Missing configuration"),
            "configuration_or_validation_failure",
        ),
        (
            RuntimeError("Unexpected failure"),
            "unexpected_failure",
        ),
    ],
)


def test_classify_investigation_failure(error, expected):
    assert classify_investigation_failure(error) == expected


@pytest.mark.asyncio
async def test_investigation_continues_after_temporary_gemini_failure():
    product = make_product_with_offer()

    first_url = "https://store.example.com/first"
    second_url = "https://store.example.com/second"

    sources = [
        SearchResult(title="First source", url=first_url),
        SearchResult(title="Second source", url=second_url),
    ]

    pages = {
        url: RetrievedPage(
            url=url,
            title=product.title,
            text="Product specifications",
            retrieved_at=datetime.now(UTC),
        )
        for url in (first_url, second_url)
    }

    search = AsyncMock()
    search.search.return_value = sources

    browser = AsyncMock()
    browser.retrieve.side_effect = lambda url: pages[url]

    assessor = Mock()
    assessor.assess_external_evidence.side_effect = [
        ServerError(
            503,
            {"error": {"message": "Temporarily unavailable"}},
        ),
        ExternalEvidenceFinding(
            claim="Supports product specifications",
            product_match=ProductMatch.MATCH,
            status=ClaimStatus.SUPPORTED,
            explanation="The specification supports the claim.",
            evidence_excerpt="Product specifications",
        ),
    ]

    service = InvestigationService(
        search_provider=search,
        browser_provider=browser,
        evidence_assessor=assessor,
    )

    result = await service.investigate_and_assess(
        product,
        "Supports product specifications",
    )

    assert result.outcome == "assessed"
    assert result.page.url == second_url
    assert result.attempted_urls == [first_url, second_url]
    assert assessor.assess_external_evidence.call_count == 2