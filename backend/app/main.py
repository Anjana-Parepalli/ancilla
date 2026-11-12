import hashlib
import logging
import os
import secrets
from contextlib import asynccontextmanager
from pathlib import Path
from uuid import UUID

import requests
from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from google.genai.errors import ServerError
from pydantic import BaseModel, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .checkout_persistence import CheckoutRepository
from .domain.assessment import DecisionAction, EvidenceOrigin
from .domain.checkout import PurchaseManifest
from .domain.controlled_offers import load_controlled_offers
from .domain.models import RequestInput, ShoppingSession, TimelineEvent
from .domain.policy import decide_live
from .orchestrator import Orchestrator
from .persistence import LiveShoppingRepository, SessionRepository
from .providers.catalog import FixtureCatalog
from .providers.channel3 import Channel3Client
from .providers.gemini import GeminiClient
from .providers.kernel import KernelBrowserProvider
from .providers.paypal import (
    PayPalSandboxClient,
    extract_sandbox_approval_url,
    validate_approved_order,
    validate_capture_result,
)
from .providers.tavily import TavilySearchProvider
from .services.investigation import (
    InvestigationResult,
    InvestigationService,
    classify_investigation_failure,
    classify_source_origin,
)
from .services.shopping import (
    ShoppingResult,
    ShoppingService,
    apply_investigation_result,
    build_investigation_context,
)

ROOT = Path(__file__).resolve().parents[2]
COOKIE = "ancilla_owner"
logger = logging.getLogger(__name__)

class ShoppingSearchInput(BaseModel):
    request: str = Field(min_length=1)
    limit: int = Field(default=10, ge=1, le=30)

class LiveShoppingResponse(BaseModel):
    snapshot_id: str
    status: str
    result: ShoppingResult

class InvestigationSelectionInput(BaseModel):
    product_id: str = Field(min_length=1)
    claim: str = Field(min_length=1)

class CheckoutManifestInput(BaseModel):
    snapshot_id: UUID
    offer_id: str = Field(min_length=1)

class CheckoutOrderInput(BaseModel):
    manifest_id: UUID

class CheckoutCaptureInput(BaseModel):
    manifest_id: UUID

class CheckoutAuthorizationInput(BaseModel):
    manifest_id: UUID
    acknowledged_total: str
    acknowledged_currency: str
    acknowledged_offer_id: str
    confirm: bool

def select_investigation_target(
    shopping: ShoppingResult,
) -> tuple[str, str]:
    """Select an investigation target using Ancilla's policy."""

    decision = decide_live(
        requirements=shopping.requirements,
        assessments=shopping.assessments,
        context=build_investigation_context(shopping),
    )

    if (
        decision.action != DecisionAction.INVESTIGATE
        or not decision.candidate_id
        or not decision.investigation_target
    ):
        raise ValueError(
            "No policy-authorized investigation is available"
        )

    matching_products = [
        product
        for product in shopping.products
        if product.id == decision.candidate_id
    ]

    matching_assessments = [
        assessment
        for assessment in shopping.assessments
        if assessment.product_id == decision.candidate_id
    ]

    if (
        len(matching_products) != 1
        or len(matching_assessments) != 1
    ):
        raise ValueError(
            "Investigation target has invalid product or "
            "assessment identity"
        )

    return decision.candidate_id, decision.investigation_target

def select_user_investigation_target(
    shopping: ShoppingResult,
    selection: InvestigationSelectionInput,
) -> tuple[str, str]:
    """Validate a user-selected investigation target."""

    context = build_investigation_context(shopping)

    product_id = selection.product_id
    claim = selection.claim

    if (
        sum(product.id == product_id for product in shopping.products) != 1
        or sum(
            assessment.product_id == product_id
            for assessment in shopping.assessments
        ) != 1
    ):
        raise ValueError(
            "Selected product has invalid product or assessment identity"
        )

    if not context.can_investigate(product_id, claim):
        raise ValueError(
            "Selected claim is not eligible for investigation "
            "or the investigation limit has been reached"
        )

    return product_id, claim

def owner_hash(request: Request) -> str:
    token = request.cookies.get(COOKIE)
    if not token:
        raise HTTPException(status_code=404, detail="Session not found in this browser.")
    return hashlib.sha256(token.encode()).hexdigest()

def get_or_create_owner(
    request: Request,
    response: Response,
) -> str:
    token = request.cookies.get(COOKIE)

    if not token:
        token = secrets.token_urlsafe(32)

        response.set_cookie(
            COOKIE,
            token,
            httponly=True,
            samesite="strict",
            secure=request.url.scheme == "https",
            max_age=60 * 60 * 24 * 7,
        )

    return hashlib.sha256(token.encode()).hexdigest()

def create_app(database_path: Path | None = None, max_steps: int | None = None) -> FastAPI:
    repository = SessionRepository(
        database_path or Path(os.environ.get("ANCILLA_DATABASE_PATH", str(ROOT / "ancilla.db")))
    )

    live_repository = LiveShoppingRepository(repository.path)
    checkout_repository = CheckoutRepository(repository.path)

    limit = (
        max_steps if max_steps is not None else int(os.environ.get("MAX_INVESTIGATION_STEPS", "3"))
    )
    
    if not 0 <= limit <= 3:
        raise ValueError("MAX_INVESTIGATION_STEPS must be between 0 and 3")
    provider = FixtureCatalog()
    orchestrator = Orchestrator(provider, max_steps=limit)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        repository.initialize()
        live_repository.initialize()
        checkout_repository.initialize()
        yield

    app = FastAPI(
        title="Ancilla · Uncertainty-Aware Shopping Agent",
        version="0.1.0",
        lifespan=lifespan
    )
    app.add_middleware(
        TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "testserver"]
    )

    @app.middleware("http")
    async def browser_boundary(request: Request, call_next):
        if request.method in {"POST", "PUT", "PATCH", "DELETE"}:
            origin = request.headers.get("origin")
            expected = f"{request.url.scheme}://{request.url.netloc}"

            if origin and origin != expected:
                return JSONResponse(
                    {"detail": "Cross-origin writes are not allowed."},
                    status_code=403,
                )

            # Require JSON only when a request actually contains a body.
            has_body = (
                request.headers.get("content-length", "0") != "0"
                or "transfer-encoding" in request.headers
            )

            if has_body:
                content_type = (
                    request.headers.get("content-type", "")
                    .split(";")[0]
                    .strip()
                    .lower()
                )

                if content_type != "application/json":
                    return JSONResponse(
                        {"detail": "Use an application/json request."},
                        status_code=415,
                    )

        response = await call_next(request)

        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Cache-Control"] = "no-store"

        if not request.url.path.startswith(("/docs", "/redoc")):
            response.headers["Content-Security-Policy"] = (
                "default-src 'self'; "
                "script-src 'self'; "
                "style-src 'self'; "
                "img-src 'self' data: https:; "
                "connect-src 'self'; "
                "frame-ancestors 'none'; "
                "base-uri 'none'"
            )

        return response

    @app.exception_handler(KeyError)
    async def missing_session(request: Request, error: KeyError):
        return JSONResponse({"detail": "Session not found in this browser."}, status_code=404)

    @app.get("/api/health")
    def health():
        return {"status": "ok", "data_mode": "live", "checkout_available": False}

    @app.get("/api/products/search")
    def search_products(
        query: str,
        limit: int = 10,
        max_price: float | None = None,
    ):
        try:
            client = Channel3Client()

            products = client.search(
                query=query,
                limit=limit,
                max_price=max_price,
            )

            return {
                "query": query,
                "count": len(products),
                "products": [
                    product.model_dump(mode="json")
                    for product in products
                ],
            }

        except ValueError as error:
            raise HTTPException(
                status_code=503,
                detail=str(error),
            ) from error

        except requests.RequestException as error:
            raise HTTPException(
                status_code=502,
                detail="Channel3 product search failed.",
            ) from error

    @app.post(
        "/api/shopping/search",
        response_model=ShoppingResult,
    )
    def shopping_search(payload: ShoppingSearchInput):
        try:
            service = ShoppingService(
                interpreter=GeminiClient(),
                catalog=Channel3Client(),
            )

            return service.search(
                request=payload.request,
                limit=payload.limit,
            )

        except ValueError as error:
            raise HTTPException(
                status_code=503,
                detail=f"Shopping service error: {type(error).__name__}: {error}",
            ) from error

        except requests.RequestException as error:
            raise HTTPException(
                status_code=502,
                detail="Product discovery failed.",
            ) from error

    @app.post(
        "/api/shopping/discover",
        response_model=LiveShoppingResponse,
        status_code=201,
    )
    def discover_shopping(
        payload: ShoppingSearchInput,
        request: Request,
        response: Response,
    ):
        try:
            service = ShoppingService(
                interpreter=GeminiClient(),
                catalog=Channel3Client(),
            )

            discovered = service.discover(
                request=payload.request,
                limit=payload.limit,
            )

            owner = get_or_create_owner(request, response)

            snapshot_id = live_repository.create(
                result=discovered,
                owner_hash=owner,
            )

            return LiveShoppingResponse(
                snapshot_id=snapshot_id,
                status="discovered",
                result=discovered,
            )

        except Exception as error:
            logger.exception("Shopping discovery failed")

            raise HTTPException(
                status_code=502,
                detail="Shopping discovery is temporarily unavailable.",
            ) from error

    @app.post(
        "/api/shopping/{snapshot_id}/assess",
        response_model=LiveShoppingResponse,
    )
    def assess_shopping(
        snapshot_id: UUID,
        request: Request,
    ):
        owner = owner_hash(request)
        snapshot_key = str(snapshot_id)

        try:
            discovered, status, version = live_repository.get(
                snapshot_key,
                owner,
            )
        except KeyError as error:
            raise HTTPException(
                status_code=404,
                detail="Shopping session not found.",
            ) from error

        if status != "discovered":
            raise HTTPException(
                status_code=409,
                detail="This shopping session has already been assessed.",
            )

        reserved = live_repository.reserve_assessment(
            snapshot_id=snapshot_key,
            owner_hash=owner,
            expected_version=version,
        )

        if not reserved:
            raise HTTPException(
                status_code=409,
                detail="Assessment is already in progress.",
            )

        try:
            service = ShoppingService(
                interpreter=GeminiClient(),
                catalog=Channel3Client(),
            )

            assessed = service.assess(discovered)

            assessed.decision = decide_live(
                requirements=assessed.requirements,
                assessments=assessed.assessments,
                context=build_investigation_context(
                    assessed,
                    max_investigations=2,
                ),
            )

        except ServerError as error:
            logger.warning(
                "Gemini catalog assessment unavailable: %s",
                type(error).__name__,
            )

            live_repository.release_assessment(
                snapshot_id=snapshot_key,
                owner_hash=owner,
                expected_version=version + 1,
            )

            raise HTTPException(
                status_code=503,
                detail=(
                    "AI product analysis is temporarily unavailable. "
                    "Your discovered products have been preserved."
                ),
                headers={"Retry-After": "15"},
            ) from error

        except Exception as error:
            logger.exception("Catalog assessment failed")

            live_repository.release_assessment(
                snapshot_id=snapshot_key,
                owner_hash=owner,
                expected_version=version + 1,
            )

            raise HTTPException(
                status_code=502,
                detail=(
                    "Product analysis failed. "
                    "Your discovered products have been preserved."
                ),
            ) from error

        saved = live_repository.save_assessment(
            snapshot_id=snapshot_key,
            owner_hash=owner,
            result=assessed,
            expected_version=version + 1,
        )

        if not saved:
            live_repository.release_assessment(
                snapshot_id=snapshot_key,
                owner_hash=owner,
                expected_version=version + 1,
            )

            raise HTTPException(
                status_code=409,
                detail="Shopping session changed during assessment.",
            )

        return LiveShoppingResponse(
            snapshot_id=snapshot_key,
            status="assessed",
            result=assessed,
        )

    
    @app.post(
        "/api/shopping/{snapshot_id}/investigate",
        response_model=LiveShoppingResponse,
    )
    async def investigate_shopping(
        snapshot_id: UUID,
        request: Request,
        selection: InvestigationSelectionInput | None = None,
    ):
        owner = owner_hash(request)
        snapshot_key = str(snapshot_id)

        try:
            shopping, status, version = live_repository.get(
                snapshot_key,
                owner,
            )
        except KeyError as error:
            raise HTTPException(
                status_code=404,
                detail="Shopping session not found.",
            ) from error

        if status != "assessed":
            raise HTTPException(
                status_code=409,
                detail="Shopping session is not ready for investigation.",
            )

        try:
            if selection is None:
                product_id, claim = select_investigation_target(shopping)
            else:
                product_id, claim = select_user_investigation_target(
                    shopping,
                    selection,
                )
        except ValueError as error:
            raise HTTPException(
                status_code=409,
                detail=str(error),
            ) from error

        product = next(
            item for item in shopping.products
            if item.id == product_id
        )

        reserved = live_repository.reserve_investigation(
            snapshot_id=snapshot_key,
            owner_hash=owner,
            expected_version=version,
        )

        if not reserved:
            raise HTTPException(
                status_code=409,
                detail="Investigation is already in progress.",
            )

        try:
            service = InvestigationService(
                search_provider=TavilySearchProvider(),
                browser_provider=KernelBrowserProvider(),
                evidence_assessor=GeminiClient(),
            )

            investigation = await service.investigate_and_assess(
                product,
                claim,
            )

            # Manufacturer provenance must not be assigned merely
            # because a webpage was successfully retrieved.
            origin = EvidenceOrigin.NONE

            if investigation.page is not None:
                origin = classify_source_origin(
                    product=product,
                    source_url=investigation.page.url,
                )

            # Until general source classification is implemented,
            # do not merge evidence from unclassified sources.
            if (
                investigation.outcome == "assessed"
                and origin == EvidenceOrigin.NONE
            ):
                investigation = investigation.model_copy(
                    update={
                        "outcome": "source_provenance_unverified",
                    }
                )

            updated = apply_investigation_result(
                shopping=shopping,
                product_id=product_id,
                claim=claim,
                investigation=investigation,
                origin=origin,
            )

        except Exception as error:
            logger.exception("External investigation failed")

            # Preserve the failed attempt and the existing assessments.
            failed = InvestigationResult(
                product_name=product.title,
                claim=claim,
                search_query="",
                attempted_urls=[],
                outcome="failed",
            )

            try:
                updated = apply_investigation_result(
                    shopping=shopping,
                    product_id=product_id,
                    claim=claim,
                    investigation=failed,
                    origin=EvidenceOrigin.NONE,
                )
                updated.investigations[-1].failure_reason = (
                    type(error).__name__
                )
                updated.investigations[-1].failure_category = (
                    classify_investigation_failure(error)
                )
            except Exception:
                logger.exception(
                    "Could not construct failed investigation record"
                )
                live_repository.release_investigation(
                    snapshot_key,
                    owner,
                    expected_version=version + 1,
                )
                raise HTTPException(
                    status_code=502,
                    detail="Investigation failed.",
                ) from error

        saved = live_repository.save_investigation(
            snapshot_id=snapshot_key,
            owner_hash=owner,
            result=updated,
            expected_version=version + 1,
        )

        if not saved:
            raise HTTPException(
                status_code=409,
                detail="Shopping session changed during investigation.",
            )

        return LiveShoppingResponse(
            snapshot_id=snapshot_key,
            status="assessed",
            result=updated,
        )

    @app.get("/api/shopping/{snapshot_id}/checkout-receipt")
    def get_checkout_receipt(
        snapshot_id: UUID,
        request: Request,
    ):
        owner = owner_hash(request)

        try:
            live_repository.get(str(snapshot_id), owner)
        except KeyError as error:
            raise HTTPException(
                status_code=404,
                detail="Shopping session not found.",
            ) from error

        result = checkout_repository.get_captured_receipt(
            str(snapshot_id),
            owner,
        )

        if result is None:
            return {"available": False}

        manifest, capture_id = result

        return {
            "available": True,
            "status": "captured",
            "product_title": manifest.product_title,
            "total": str(manifest.total),
            "currency": manifest.currency,
            "paypal_capture_id": capture_id,
            "sandbox_only": True,
        }

    @app.get("/api/shopping/{snapshot_id}/checkout-offer")
    def get_checkout_offer(
        snapshot_id: UUID,
        request: Request,
    ):
        owner = owner_hash(request)

        try:
            shopping, status, _ = live_repository.get(
                str(snapshot_id),
                owner,
            )
        except KeyError as error:
            raise HTTPException(
                status_code=404,
                detail="Shopping session not found.",
            ) from error

        if status != "assessed":
            return {"available": False}

        decision = shopping.decision

        if (
            decision is None
            or decision.action != DecisionAction.RECOMMEND
            or not decision.candidate_id
        ):
            return {"available": False}

        offers_path = Path(
            os.environ.get(
                "ANCILLA_CONTROLLED_OFFERS_PATH",
                str(ROOT / "controlled_offers.json"),
            )
        )

        offers = load_controlled_offers(offers_path)

        for offer in offers.values():
            if offer.product_id != decision.candidate_id:
                continue

            product = next(
                (
                    item for item in shopping.products
                    if item.id == offer.product_id
                ),
                None,
            )

            if product is None:
                continue

            if (
                offer.product_title != product.title
                or not offer.sandbox_only
            ):
                continue

            return {
                "available": True,
                "offer_id": offer.offer_id,
                "product_id": offer.product_id,
                "product_title": offer.product_title,
                "currency": offer.currency,
                "unit_price": str(offer.unit_price),
                "sandbox_only": True,
            }

        return {"available": False}

    @app.post(
        "/api/checkout/manifests",
        response_model=PurchaseManifest,
        status_code=201,
    )
    def create_checkout_manifest(
        payload: CheckoutManifestInput,
        request: Request,
    ):
        owner = owner_hash(request)

        offers_path = Path(
            os.environ.get(
                "ANCILLA_CONTROLLED_OFFERS_PATH",
                str(ROOT / "controlled_offers.json"),
            )
        )

        try:
            offers = load_controlled_offers(offers_path)

            return checkout_repository.issue(
                snapshot_id=str(payload.snapshot_id),
                owner_hash=owner,
                offer_id=payload.offer_id,
                offers=offers,
            )

        except ValueError as error:
            raise HTTPException(
                status_code=409,
                detail=str(error),
            ) from error

    @app.post("/api/checkout/orders", status_code=201)
    def create_checkout_order(
        payload: CheckoutOrderInput,
        request: Request,
    ):
        owner = owner_hash(request)
        manifest_id = str(payload.manifest_id)

        try:
            manifest = checkout_repository.reserve_order_creation(
                manifest_id=manifest_id,
                owner_hash=owner,
            )
        except ValueError as error:
            raise HTTPException(
                status_code=409,
                detail=str(error),
            ) from error

        try:
            paypal = PayPalSandboxClient()
            order = paypal.create_order(manifest)

            approval_url = extract_sandbox_approval_url(order)

            checkout_repository.record_paypal_order(
                manifest_id=manifest_id,
                owner_hash=owner,
                paypal_order_id=order["id"],
            )

            return {
                "manifest_id": manifest_id,
                "paypal_order_id": order["id"],
                "status": "awaiting_approval",
                "approval_url": approval_url,
            }

        except (requests.RequestException, ValueError) as error:
            logger.exception(
                "PayPal order creation failed for manifest %s",
                manifest_id,
            )

            raise HTTPException(
                status_code=502,
                detail=(
                    "PayPal order creation could not be completed. "
                    "The manifest remains reserved to prevent "
                    "duplicate orders."
                ),
            ) from error

    
    @app.post("/api/checkout/authorize")
    def authorize_checkout(
        payload: CheckoutAuthorizationInput,
        request: Request,
    ):
        owner = owner_hash(request)
        manifest_id = str(payload.manifest_id)

        if payload.confirm is not True:
            raise HTTPException(
                status_code=400,
                detail="Explicit purchase confirmation is required",
            )

        try:
            manifest = checkout_repository.get_manifest_for_authorization(
                manifest_id,
                owner,
            )

            if (
                payload.acknowledged_total != f"{manifest.total:.2f}"
                or payload.acknowledged_currency != manifest.currency
                or payload.acknowledged_offer_id != manifest.controlled_offer_id
            ):
                raise HTTPException(
                    status_code=409,
                    detail="Purchase acknowledgment does not match manifest",
                )

            checkout_repository.authorize_capture(
                manifest_id,
                owner,
            )

            return {
                "manifest_id": manifest_id,
                "status": "authorized",
            }

        except ValueError as error:
            raise HTTPException(
                status_code=409,
                detail=str(error),
            ) from error

    @app.get("/api/checkout/manifests/{manifest_id}/approval")
    def get_checkout_approval(
        manifest_id: UUID,
        request: Request,
    ):
        owner = owner_hash(request)

        try:
            manifest, order_id = (
                checkout_repository.get_order_for_verification(
                    str(manifest_id),
                    owner,
                )
            )
        except ValueError as error:
            raise HTTPException(
                status_code=404,
                detail=str(error),
            ) from error

        try:
            paypal = PayPalSandboxClient()
            order = paypal.get_order(order_id)

            validate_approved_order(
                order=order,
                manifest=manifest,
                expected_order_id=order_id,
            )

        except ValueError as error:
            return {
                "manifest_id": str(manifest_id),
                "status": "verification_failed",
                "detail": str(error),
            }

        except requests.RequestException:
            logger.exception(
                "PayPal approval recovery failed for manifest %s",
                manifest_id,
            )

            raise HTTPException(
                status_code=502,
                detail="Could not retrieve PayPal order status.",
            ) from None

        return {
            "manifest_id": str(manifest_id),
            "paypal_order_id": order_id,
            "status": "approved",
            "manifest": manifest.model_dump(mode="json"),
        }

    @app.post("/api/checkout/capture")
    def capture_checkout_order(
        payload: CheckoutCaptureInput,
        request: Request,
    ):
        owner = owner_hash(request)
        manifest_id = str(payload.manifest_id)

        try:
            manifest, order_id = checkout_repository.reserve_capture(
                manifest_id=manifest_id,
                owner_hash=owner,
            )
        except ValueError as error:
            raise HTTPException(
                status_code=409,
                detail=str(error),
            ) from error

        try:
            paypal = PayPalSandboxClient()

            order = paypal.get_order(order_id)

            validate_approved_order(
                order=order,
                manifest=manifest,
                expected_order_id=order_id,
            )

        except ValueError as error:
            logger.warning(
                "PayPal approval validation failed for manifest %s: %s",
                manifest_id,
                error,
            )
            raise HTTPException(
                status_code=409,
                detail=str(error),
            ) from error

        except requests.RequestException as error:
            logger.exception(
                "PayPal approval retrieval failed for manifest %s",
                manifest_id,
            )
            raise HTTPException(
                status_code=502,
                detail="Could not verify PayPal buyer approval.",
            ) from error

        try:
            result = paypal.capture_order(
                order_id=order_id,
                manifest=manifest,
            )

            capture_id = validate_capture_result(
                result=result,
                manifest=manifest,
                expected_order_id=order_id,
            )

            checkout_repository.record_capture(
                manifest_id=manifest_id,
                owner_hash=owner,
                capture_id=capture_id,
            )

            return {
                "manifest_id": manifest_id,
                "paypal_order_id": order_id,
                "paypal_capture_id": capture_id,
                "status": "captured",
            }

        except (requests.RequestException, ValueError) as error:
            logger.exception(
                "PayPal capture failed or could not be verified "
                "for manifest %s",
                manifest_id,
            )
            raise HTTPException(
                status_code=502,
                detail=(
                    "Payment capture could not be verified. "
                    "The manifest remains reserved; do not retry "
                    "without reconciliation."
                ),
            ) from error

    @app.get(
        "/api/shopping/{snapshot_id}",
        response_model=LiveShoppingResponse,
    )
    def get_shopping_snapshot(
        snapshot_id: UUID,
        request: Request,
    ):
        owner = owner_hash(request)

        try:
            result, status, _ = live_repository.get(
                str(snapshot_id),
                owner,
            )
        except KeyError as error:
            raise HTTPException(
                status_code=404,
                detail="Shopping session not found.",
            ) from error

        return LiveShoppingResponse(
            snapshot_id=str(snapshot_id),
            status=status,
            result=result,
        )

    @app.post("/api/sessions", response_model=ShoppingSession, status_code=201)
    def create_session(payload: RequestInput, request: Request, response: Response):
        token = request.cookies.get(COOKIE) or secrets.token_urlsafe(32)
        session = orchestrator.create(payload)
        repository.create(session, hashlib.sha256(token.encode()).hexdigest())
        response.set_cookie(
            COOKIE,
            token,
            httponly=True,
            samesite="strict",
            secure=request.url.scheme == "https",
            max_age=60 * 60 * 24 * 7,
        )
        return session

    @app.get("/api/sessions/{session_id}", response_model=ShoppingSession)
    def get_session(session_id: UUID, request: Request):
        return repository.get(str(session_id), owner_hash(request))

    @app.get("/api/sessions/{session_id}/events", response_model=list[TimelineEvent])
    def get_events(session_id: UUID, request: Request):
        return repository.get(str(session_id), owner_hash(request)).events

    @app.post("/api/sessions/{session_id}/run", response_model=ShoppingSession)
    def run_session(session_id: UUID, request: Request):
        return repository.update(str(session_id), owner_hash(request), orchestrator.run)

    @app.get("/api/fixtures/evidence/{evidence_id}")
    def get_fixture_source(evidence_id: str):
        source = provider.source(evidence_id)
        if source is None:
            raise HTTPException(status_code=404, detail="Fixture source not found.")
        return {"disclosure": provider.data["disclosure"], "source": source.model_dump(mode="json")}

    @app.get("/")
    def index():
        return FileResponse(ROOT / "frontend" / "index.html")

    app.mount("/static", StaticFiles(directory=ROOT / "frontend"), name="static")
    return app


app = create_app()