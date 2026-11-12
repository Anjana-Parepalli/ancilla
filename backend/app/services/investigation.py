from urllib.parse import urlsplit

from google.genai.errors import (
    ClientError,
    ServerError,
)
from pydantic import BaseModel
from starlette.concurrency import run_in_threadpool

from backend.app.domain.assessment import (
    ClaimStatus,
    EvidenceOrigin,
    ExternalEvidenceFinding,
    ProductMatch,
)
from backend.app.domain.products import Product
from backend.app.providers.gemini import GeminiClient
from backend.app.providers.kernel import (
    KernelBrowserProvider,
    RetrievedPage,
    SearchResult,
)
from backend.app.providers.tavily import TavilySearchProvider


def classify_source_origin(
    product: Product,
    source_url: str,
) -> EvidenceOrigin:
    """Classify a source using known Channel3 offer hosts.

    A matching offer host establishes catalog-linked retailer
    provenance, not independent verification.
    """

    def hostname(url: str) -> str | None:
        try:
            parsed = urlsplit(url)

            if (
                parsed.scheme.lower() != "https"
                or not parsed.hostname
                or parsed.username is not None
                or parsed.password is not None
                or parsed.port not in (None, 443)
            ):
                return None

            return parsed.hostname.lower().rstrip(".")

        except ValueError:
            return None

    source_host = hostname(source_url)

    if source_host is None:
        return EvidenceOrigin.NONE

    for offer in product.offers:
        offer_host = hostname(offer.url)

        if offer_host is not None and source_host == offer_host:
            return EvidenceOrigin.RETAILER

    return EvidenceOrigin.NONE


def classify_investigation_failure(error: Exception) -> str:
    """Classify provider failures without exposing sensitive details."""

    if isinstance(error, ServerError):
        code = getattr(error, "code", None)

        if code in (503, 504):
            return "transient_provider_failure"

        return "provider_server_failure"

    if isinstance(error, ClientError):
        code = getattr(error, "code", None)

        if code == 429:
            return "rate_limited"

        if code in (401, 403):
            return "provider_authentication_failure"

        return "provider_client_failure"

    if isinstance(error, (TimeoutError, ConnectionError)):
        return "transient_network_failure"

    if isinstance(error, ValueError):
        return "configuration_or_validation_failure"

    return "unexpected_failure"


class InvestigationResult(BaseModel):
    product_name: str
    claim: str
    search_query: str
    source: SearchResult | None = None
    page: RetrievedPage | None = None
    finding: ExternalEvidenceFinding | None = None
    attempted_urls: list[str]
    outcome: str


class InvestigationService:
    """Discover and retrieve external evidence for a product claim."""

    def __init__(
        self,
        search_provider: TavilySearchProvider,
        browser_provider: KernelBrowserProvider,
        evidence_assessor: GeminiClient | None = None,
    ):
        self.search_provider = search_provider
        self.browser_provider = browser_provider
        self.evidence_assessor = evidence_assessor

    async def investigate(
        self,
        product_name: str,
        claim: str,
    ) -> InvestigationResult:
        if not product_name.strip() or not claim.strip():
            raise ValueError("Product name and claim are required")

        query = f'"{product_name}" {claim} specifications'

        sources = await self.search_provider.search(
            query,
            max_results=5,
        )

        attempted_urls = []

        for source in sources:
            parsed = urlsplit(source.url)

            if (
                parsed.scheme != "https"
                or not parsed.hostname
                or parsed.username
                or parsed.password
                or parsed.port not in (None, 443)
            ):
                continue

            attempted_urls.append(source.url)

            try:
                page = await self.browser_provider.retrieve(
                    source.url
                )
            except (RuntimeError, ValueError, OSError):
                continue

            return InvestigationResult(
                product_name=product_name,
                claim=claim,
                search_query=query,
                source=source,
                page=page,
                attempted_urls=attempted_urls,
                outcome="retrieved",
            )

        return InvestigationResult(
            product_name=product_name,
            claim=claim,
            search_query=query,
            attempted_urls=attempted_urls,
            outcome="no_accessible_source",
        )



    async def investigate_and_assess(
        self,
        product: Product,
        claim: str,
    ) -> InvestigationResult:
        """Investigate a claim using bounded external source retrieval."""

        if self.evidence_assessor is None:
            raise RuntimeError(
                "External evidence assessor is not configured"
            )

        if not product.title.strip() or not claim.strip():
            raise ValueError("Product title and claim are required")

        query = f'"{product.title}" {claim} specifications'

        sources = await self.search_provider.search(
            query,
            max_results=5,
        )

        attempted_urls: list[str] = []

        temporary_assessment_failure = False

        # Preserve the best inconclusive finding, not merely the last page.
        matching_unresolved: InvestigationResult | None = None
        identity_unresolved: InvestigationResult | None = None

        for source in sources:
            if len(attempted_urls) >= 3:
                break

            try:
                parsed = urlsplit(source.url)

                if (
                    parsed.scheme != "https"
                    or not parsed.hostname
                    or parsed.username
                    or parsed.password
                    or parsed.port not in (None, 443)
                ):
                    continue

            except ValueError:
                continue

            if source.url in attempted_urls:
                continue

            attempted_urls.append(source.url)

            try:
                page = await self.browser_provider.retrieve(
                    source.url
                )
            except (RuntimeError, ValueError, OSError):
                continue

            try:
                finding = await run_in_threadpool(
                    self.evidence_assessor.assess_external_evidence,
                    product=product,
                    claim=claim,
                    page=page,
                )
            except ServerError as error:
                if getattr(error, "code", None) not in (503, 504):
                    raise
                temporary_assessment_failure = True
                continue
            except ClientError as error:
                if getattr(error, "code", None) != 429:
                    raise
                temporary_assessment_failure = True
                continue

            assessed_result = InvestigationResult(
                product_name=product.title,
                claim=claim,
                search_query=query,
                source=source,
                page=page,
                finding=finding,
                attempted_urls=attempted_urls.copy(),
                outcome="assessed",
            )

            if finding.product_match != ProductMatch.MATCH:
                assessed_result.outcome = "product_identity_unresolved"

                if identity_unresolved is None:
                    identity_unresolved = assessed_result

                continue

            if finding.status in {
                ClaimStatus.UNKNOWN,
                ClaimStatus.INSUFFICIENT,
            }:
                assessed_result.outcome = "claim_unresolved"

                if matching_unresolved is None:
                    matching_unresolved = assessed_result

                continue

            # The source matches the product and provides claim evidence.
            return assessed_result

        best_result = matching_unresolved or identity_unresolved

        if best_result is not None:
            best_result.attempted_urls = attempted_urls.copy()
            return best_result

        return InvestigationResult(
            product_name=product.title,
            claim=claim,
            search_query=query,
            attempted_urls=attempted_urls,
            outcome=(
                "provider_temporarily_unavailable"
                if temporary_assessment_failure
                else "no_accessible_source"
            ),
        )