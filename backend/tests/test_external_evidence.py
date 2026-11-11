import json
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from google.genai.errors import ClientError, ServerError

from backend.app.domain.assessment import (
    ClaimStatus,
    ProductMatch,
)
from backend.app.domain.products import Product
from backend.app.providers.gemini import GeminiClient
from backend.app.providers.kernel import RetrievedPage

CLAIM = "Supports Bluetooth multipoint connectivity"

SOURCE_URL = "https://cubittofficial.com/products/power-headphones"

EXCERPT = "Supports Bluetooth multipoint connectivity."

PAGE_TEXT = (
    "Cubitt Power Headphones\n"
    "Wireless headphones with hybrid ANC.\n"
    "Supports Bluetooth multipoint connectivity."
)


@pytest.fixture
def product():
    return Product.model_construct(
        id="cubitt-test",
        title="Cubitt Power Headphones",
        description="Wireless headphones with hybrid ANC",
        key_features=[],
        structured_attributes={},
    )


@pytest.fixture
def page():
    return RetrievedPage(
        url=SOURCE_URL,
        title="Cubitt Power Headphones",
        text=PAGE_TEXT,
    )


def make_client(finding):
    """Create a GeminiClient without contacting Gemini."""

    client = GeminiClient.__new__(GeminiClient)

    generate_content = Mock(
        return_value=SimpleNamespace(
            text=json.dumps(finding)
        )
    )

    client.client = SimpleNamespace(
        models=SimpleNamespace(
            generate_content=generate_content
        )
    )

    client.evidence_model = "mock-evidence-model"

    return client, generate_content


def finding(
    *,
    product_match="match",
    claim=CLAIM,
    status="supported",
    excerpt=EXCERPT,
):
    return {
        "product_match": product_match,
        "claim": claim,
        "status": status,
        "evidence_excerpt": excerpt,
        "explanation": "Assessment based on the retrieved webpage.",
    }


def test_accepts_grounded_supported_claim(product, page):
    client, generate = make_client(finding())

    result = client.assess_external_evidence(
        product,
        CLAIM,
        page,
    )

    assert result.product_match == ProductMatch.MATCH
    assert result.status == ClaimStatus.SUPPORTED
    assert result.evidence_excerpt == EXCERPT

    generate.assert_called_once()

    assert (
        generate.call_args.kwargs["model"]
        == "mock-evidence-model"
    )


def test_rejects_fabricated_excerpt(product, page):
    client, _ = make_client(
        finding(excerpt="Supports Bluetooth 6.0 multipoint.")
    )

    with pytest.raises(ValueError, match="excerpt"):
        client.assess_external_evidence(product, CLAIM, page)


def test_rejects_wrong_product(product, page):
    client, _ = make_client(
        finding(product_match="mismatch")
    )

    with pytest.raises(ValueError, match="mismatched"):
        client.assess_external_evidence(product, CLAIM, page)


def test_rejects_uncertain_product_identity(product, page):
    client, _ = make_client(
        finding(product_match="uncertain")
    )

    with pytest.raises(ValueError, match="unidentified"):
        client.assess_external_evidence(product, CLAIM, page)


def test_rejects_unexpected_claim(product, page):
    client, _ = make_client(
        finding(claim="Supports USB-C charging")
    )

    with pytest.raises(ValueError, match="unexpected claim"):
        client.assess_external_evidence(product, CLAIM, page)


def test_accepts_unresolved_claim(product, page):
    client, _ = make_client(
        finding(
            product_match="match",
            status="insufficient_evidence",
            excerpt=None,
        )
    )

    result = client.assess_external_evidence(
        product,
        CLAIM,
        page,
    )

    assert result.status == ClaimStatus.INSUFFICIENT
    assert result.evidence_excerpt is None


def test_accepts_uncertain_identity_when_unresolved(product, page):
    client, _ = make_client(
        finding(
            product_match="uncertain",
            status="unknown",
            excerpt=None,
        )
    )

    result = client.assess_external_evidence(
        product,
        CLAIM,
        page,
    )

    assert result.product_match == ProductMatch.UNCERTAIN
    assert result.status == ClaimStatus.UNKNOWN


def test_rejects_unquoted_supported_claim(product, page):
    client, _ = make_client(
        finding(excerpt=None)
    )

    with pytest.raises(ValueError, match="excerpt"):
        client.assess_external_evidence(product, CLAIM, page)


def test_rejects_fabricated_excerpt_on_unknown_claim(product, page):
    client, _ = make_client(
        finding(
            status="unknown",
            excerpt="This text does not exist on the page.",
        )
    )

    with pytest.raises(ValueError, match="excerpt"):
        client.assess_external_evidence(product, CLAIM, page)

@pytest.mark.parametrize("status_code", [503, 504])
def test_evidence_retry_succeeds_after_transient_failure(
    monkeypatch,
    status_code,
):
    client = GeminiClient.__new__(GeminiClient)
    client.evidence_model = "test-model"

    generate = Mock(
        side_effect=[
            ServerError(
                status_code,
                {"error": {"message": "Temporarily unavailable"}},
            ),
            Mock(text='{"ok": true}'),
        ]
    )

    client.client = Mock()
    client.client.models.generate_content = generate

    monkeypatch.setattr(
        "backend.app.providers.gemini.time.sleep",
        lambda _: None,
    )

    response = client._generate_evidence_with_retry(
        contents="test",
        config=Mock(),
    )

    assert response.text == '{"ok": true}'
    assert generate.call_count == 2


def test_evidence_retry_stops_after_two_failures(monkeypatch):
    client = GeminiClient.__new__(GeminiClient)
    client.evidence_model = "test-model"

    generate = Mock(
        side_effect=ServerError(
            503,
            {"error": {"message": "Unavailable"}},
        )
    )

    client.client = Mock()
    client.client.models.generate_content = generate

    monkeypatch.setattr(
        "backend.app.providers.gemini.time.sleep",
        lambda _: None,
    )

    with pytest.raises(ServerError):
        client._generate_evidence_with_retry(
            contents="test",
            config=Mock(),
        )

    assert generate.call_count == 2


def test_evidence_retry_does_not_retry_rate_limit():
    client = GeminiClient.__new__(GeminiClient)
    client.evidence_model = "test-model"

    generate = Mock(
        side_effect=ClientError(
            429,
            {"error": {"message": "Rate limited"}},
        )
    )

    client.client = Mock()
    client.client.models.generate_content = generate

    with pytest.raises(ClientError):
        client._generate_evidence_with_retry(
            contents="test",
            config=Mock(),
        )

    assert generate.call_count == 1