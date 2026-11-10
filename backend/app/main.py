import hashlib
import os
import secrets
from contextlib import asynccontextmanager
from pathlib import Path
from uuid import UUID
from pydantic import BaseModel, Field

import requests
from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .domain.models import RequestInput, ShoppingSession, TimelineEvent
from .orchestrator import Orchestrator
from .persistence import SessionRepository
from .providers.catalog import FixtureCatalog
from .providers.channel3 import Channel3Client
from .providers.gemini import GeminiClient
from .services.shopping import ShoppingResult, ShoppingService

ROOT = Path(__file__).resolve().parents[2]
COOKIE = "ancilla_owner"


class ShoppingSearchInput(BaseModel):
    request: str = Field(min_length=1)
    limit: int = Field(default=10, ge=1, le=30)

def owner_hash(request: Request) -> str:
    token = request.cookies.get(COOKIE)
    if not token:
        raise HTTPException(status_code=404, detail="Session not found in this browser.")
    return hashlib.sha256(token.encode()).hexdigest()


def create_app(database_path: Path | None = None, max_steps: int | None = None) -> FastAPI:
    repository = SessionRepository(
        database_path or Path(os.environ.get("ANCILLA_DATABASE_PATH", str(ROOT / "ancilla.db")))
    )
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
                    {"detail": "Cross-origin writes are not allowed."}, status_code=403
                )
            if request.headers.get("content-type", "").split(";")[0].strip() != "application/json":
                return JSONResponse({"detail": "Use an application/json request."}, status_code=415)
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Cache-Control"] = "no-store"
        if not request.url.path.startswith(("/docs", "/redoc")):
            response.headers["Content-Security-Policy"] = (
                "default-src 'self'; script-src 'self'; style-src 'self'; "
                "img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'"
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