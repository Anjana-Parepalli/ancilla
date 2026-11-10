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

from .domain.models import RequestInput, ShoppingSession, TimelineEvent
from .orchestrator import Orchestrator
from .persistence import LiveShoppingRepository, SessionRepository
from .providers.catalog import FixtureCatalog
from .providers.channel3 import Channel3Client
from .providers.gemini import GeminiClient
from .services.shopping import ShoppingResult, ShoppingService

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
        yield

    app = FastAPI(title="Ancilla · fixture research demo", version="0.1.0", lifespan=lifespan)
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
        return {"status": "ok", "data_mode": "fixture", "checkout_available": False}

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