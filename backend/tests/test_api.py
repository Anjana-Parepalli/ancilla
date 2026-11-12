import hashlib
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import AsyncMock

import pytest
from fastapi.testclient import TestClient

from backend.app.domain.assessment import (
    CandidateAssessment,
    ClaimAssessment,
    ClaimStatus,
    DecisionAction,
    ExternalEvidenceFinding,
    Feasibility,
    ProductMatch,
)
from backend.app.domain.models import RequestInput
from backend.app.domain.policy import decide_live
from backend.app.domain.products import Offer, Price, Product
from backend.app.domain.requirements import ShoppingRequirements
from backend.app.main import create_app
from backend.app.persistence import LiveShoppingRepository, SessionRepository
from backend.app.providers.kernel import RetrievedPage, SearchResult
from backend.app.services.investigation import InvestigationResult
from backend.app.services.shopping import (
    ShoppingResult,
    build_investigation_context,
)


def test_full_flow_restores_state_and_exposes_trace(client, example):
    response = client.post("/api/sessions", json={"text": example})
    assert response.status_code == 201
    assert "HttpOnly" in response.headers["set-cookie"]
    assert "SameSite=strict" in response.headers["set-cookie"]
    session = response.json()
    path = f"/api/sessions/{session['id']}"
    assert session["decisions"][-1]["action"] == "INVESTIGATE"
    for evidence in session["evidence"]:
        assert client.get(evidence["source_url"]).status_code == 200
    final = client.post(f"{path}/run", json={}).json()
    assert final["decisions"][-1]["selected_candidate_id"] == "alder-m75"
    assert client.get(path).json() == final
    assert client.post(f"{path}/run", json={}).json() == final
    assert client.get(f"{path}/events").json() == final["events"]
    assert client.get("/").status_code == 200
    assert client.get("/static/app.js").status_code == 200


def test_sessions_survive_server_restart_with_same_browser(tmp_path, example):
    path = tmp_path / "durable.db"
    with TestClient(create_app(path)) as first:
        session = first.post("/api/sessions", json={"text": example}).json()
        cookies = dict(first.cookies)
    with TestClient(create_app(path)) as second:
        second.cookies.update(cookies)
        assert second.get(f"/api/sessions/{session['id']}").json() == session


def test_another_browser_cannot_read_or_modify_a_session(client, example):
    session = client.post("/api/sessions", json={"text": example}).json()
    path = f"/api/sessions/{session['id']}"
    client.cookies.clear()
    assert client.get(path).status_code == 404
    assert client.get(f"{path}/events").status_code == 404
    assert client.post(f"{path}/run", json={}).status_code == 404


def test_cross_origin_writes_and_form_posts_are_rejected(client, example):
    assert (
        client.post(
            "/api/sessions", json={"text": example}, headers={"Origin": "https://unrelated.example"}
        ).status_code
        == 403
    )
    assert client.post("/api/sessions", data={"text": example}).status_code == 415
    assert (
        client.post(
            "/api/sessions", json={"text": example}, headers={"Origin": "http://testserver"}
        ).status_code
        == 201
    )


def test_checkout_is_unavailable_and_cannot_be_enabled_by_client(client, example):
    assert client.get("/api/health").json()["checkout_available"] is False
    assert client.post("/api/checkout/orders", json={}).status_code == 422
    assert (
        client.post("/api/sessions", json={"text": example, "authorized": True}).status_code == 422
    )


def test_source_endpoint_labels_fixtures_and_missing_records(client):
    response = client.get("/api/fixtures/evidence/alder-macos-review")
    assert response.status_code == 200
    assert "fictional" in response.json()["disclosure"]
    assert client.get("/api/fixtures/evidence/missing").status_code == 404


def test_server_budget_limit_caps_client_request(tmp_path, example):
    with TestClient(create_app(tmp_path / "zero.db", max_steps=0)) as client:
        response = client.post(
            "/api/sessions", json={"text": example, "max_investigation_steps": 3}
        )
        assert response.json()["max_investigation_steps"] == 0
        assert response.json()["decisions"][-1]["selected_candidate_id"] == "boreal-s68"


def test_concurrent_research_retries_spend_exactly_one_lookup(tmp_path, orchestrator, example):
    repository = SessionRepository(tmp_path / "concurrent.db")
    repository.initialize()
    session = orchestrator.create(RequestInput(text=example))
    repository.create(session, "owner")
    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(
            pool.map(lambda _: repository.update(session.id, "owner", orchestrator.run), range(4))
        )
    assert all(result.steps_used == 1 for result in results)
    final = repository.get(session.id, "owner")
    assert len([e for e in final.events if e.kind == "investigation"]) == 1


def test_security_headers_and_host_validation(client):
    response = client.get("/")
    assert "frame-ancestors 'none'" in response.headers["content-security-policy"]
    assert response.headers["x-content-type-options"] == "nosniff"
    assert client.get("/", headers={"Host": "attacker.example"}).status_code == 400

@pytest.mark.parametrize(
    "source_url,expected_action,expected_status",
    [
        (
            "https://store.example.com/products/laptop",
            "recommend",
            "supported",
        ),
        (
            "https://unverified.example.net/products/laptop",
            "abstain",
            "unknown",
        ),
    ],
)
def test_live_investigation_updates_persisted_decision(
    client,
    tmp_path,
    monkeypatch,
    source_url,
    expected_action,
    expected_status,
):
    """A policy-authorized investigation changes the saved decision."""

    from backend.app import main as main_module

    monkeypatch.setattr(
        main_module,
        "TavilySearchProvider",
        lambda: object(),
    )
    monkeypatch.setattr(
        main_module,
        "KernelBrowserProvider",
        lambda: object(),
    )
    monkeypatch.setattr(
        main_module,
        "GeminiClient",
        lambda: object(),
    )

    product_id = "laptop-test"
    claim = "Has at least 32 GB installed RAM"

    product = Product.model_construct(
        id=product_id,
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

    requirements = ShoppingRequirements(
        search_query="laptop with 32 GB RAM",
        budget=1500,
        currency="USD",
        hard_constraints=[claim],
        preferences=[],
        clarification_needed=[],
    )

    assessment = CandidateAssessment(
        product_id=product_id,
        feasibility=Feasibility.UNRESOLVED,
        hard_constraints=[
            ClaimAssessment(
                claim=claim,
                status=ClaimStatus.UNKNOWN,
                explanation="Installed RAM is not established.",
            )
        ],
        important_unknowns=[claim],
        explanation="Mandatory requirement unresolved.",
    )

    shopping = ShoppingResult(
        requirements=requirements,
        products=[product],
        assessments=[assessment],
    )

    shopping.decision = decide_live(
        requirements,
        shopping.assessments,
        context=build_investigation_context(shopping),
    )

    assert shopping.decision.action == DecisionAction.INVESTIGATE

    # Establish the same browser ownership used by the API.
    owner_token = "test-owner-token"
    client.cookies.set("ancilla_owner", owner_token)
    owner = hashlib.sha256(owner_token.encode()).hexdigest()

    repository = LiveShoppingRepository(tmp_path / "test.db")
    snapshot_id = repository.create(shopping, owner)

    assert repository.reserve_assessment(
        snapshot_id,
        owner,
        expected_version=0,
    )

    assert repository.save_assessment(
        snapshot_id,
        owner,
        shopping,
        expected_version=1,
    )

    investigation = InvestigationResult(
        product_name=product.title,
        claim=claim,
        search_query="Example Laptop RAM specifications",
        source=SearchResult(
            title="Example Laptop Specifications",
            url=source_url,
        ),
        page=RetrievedPage(
            url=source_url,
            title="Example Laptop Specifications",
            text="Installed memory: 32 GB",
        ),
        finding=ExternalEvidenceFinding(
            product_match=ProductMatch.MATCH,
            claim=claim,
            status=ClaimStatus.SUPPORTED,
            evidence_excerpt="Installed memory: 32 GB",
            explanation="The source explicitly specifies 32 GB RAM.",
        ),
        attempted_urls=[source_url],
        outcome="assessed",
    )

    mock_assessment = AsyncMock(return_value=investigation)

    monkeypatch.setattr(
        main_module.InvestigationService,
        "investigate_and_assess",
        mock_assessment,
    )

    response = client.post(
        f"/api/shopping/{snapshot_id}/investigate"
    )

    assert response.status_code == 200, response.text

    data = response.json()

    assert data["status"] == "assessed"
    assert data["result"]["decision"]["action"] == expected_action

    if expected_action == "recommend":
        assert data["result"]["decision"]["candidate_id"] == product_id
    else:
        assert data["result"]["decision"]["candidate_id"] is None

    assert (
        data["result"]["assessments"][0]["hard_constraints"][0]["status"]
        == expected_status
    )
    assert len(data["result"]["investigations"]) == 1

    record = data["result"]["investigations"][0]

    if expected_action == "abstain":
        assert record["outcome"] == "source_provenance_unverified"
        assert record["source_url"] == source_url
        assert record["finding_status"] == "supported"

    # The decision and evidence must survive a separate GET request.
    restored = client.get(
        f"/api/shopping/{snapshot_id}"
    )

    assert restored.status_code == 200
    assert restored.json()["result"] == data["result"]

    mock_assessment.assert_awaited_once()


def test_live_investigation_provider_failure(
    client,
    tmp_path,
    monkeypatch,
):
    """Provider failures are recorded without changing product evidence."""

    from backend.app import main as main_module

    monkeypatch.setattr(
        main_module,
        "TavilySearchProvider",
        lambda: object(),
    )
    monkeypatch.setattr(
        main_module,
        "KernelBrowserProvider",
        lambda: object(),
    )
    monkeypatch.setattr(
        main_module,
        "GeminiClient",
        lambda: object(),
    )

    product_id = "laptop-test"
    claim = "Has at least 32 GB installed RAM"

    product = Product(
        id=product_id,
        title="Example Laptop",
        description="Laptop with configurable memory",
        offers=[
            Offer(
                url="https://store.example.com/products/laptop",
                domain="store.example.com",
                price=Price(price="999", currency="USD"),
            )
        ],
    )

    requirements = ShoppingRequirements(
        search_query="laptop with 32 GB RAM",
        budget=1500,
        currency="USD",
        hard_constraints=[claim],
        preferences=[],
        clarification_needed=[],
    )

    assessment = CandidateAssessment(
        product_id=product_id,
        feasibility=Feasibility.UNRESOLVED,
        hard_constraints=[
            ClaimAssessment(
                claim=claim,
                status=ClaimStatus.UNKNOWN,
                explanation="Installed RAM is not established.",
            )
        ],
        important_unknowns=[claim],
        explanation="Mandatory requirement unresolved.",
    )

    shopping = ShoppingResult(
        requirements=requirements,
        products=[product],
        assessments=[assessment],
    )

    shopping.decision = decide_live(
        requirements=shopping.requirements,
        assessments=shopping.assessments,
        context=build_investigation_context(shopping),
    )

    assert shopping.decision.action == DecisionAction.INVESTIGATE

    owner_token = "failure-test-owner"
    client.cookies.set("ancilla_owner", owner_token)
    owner = hashlib.sha256(owner_token.encode()).hexdigest()

    repository = LiveShoppingRepository(tmp_path / "test.db")
    snapshot_id = repository.create(shopping, owner)

    assert repository.reserve_assessment(
        snapshot_id,
        owner,
        expected_version=0,
    )

    assert repository.save_assessment(
        snapshot_id,
        owner,
        shopping,
        expected_version=1,
    )

    # Simulate a provider failure without contacting external services.
    async def failing_investigation(self, product, claim):
        raise RuntimeError("Simulated provider failure")

    monkeypatch.setattr(
        main_module.InvestigationService,
        "investigate_and_assess",
        failing_investigation,
    )

    path = f"/api/shopping/{snapshot_id}"

    response = client.post(f"{path}/investigate")

    # The endpoint returns the updated snapshot with a failed outcome.
    assert response.status_code == 200, response.text

    result = response.json()["result"]

    assert result["assessments"][0]["feasibility"] == "unresolved"
    assert (
        result["assessments"][0]["hard_constraints"][0]["status"]
        == "unknown"
    )

    assert result["decision"]["action"] == "abstain"

    assert len(result["investigations"]) == 1
    record = result["investigations"][0]

    assert record["product_id"] == product_id
    assert record["claim"] == claim
    assert record["outcome"] == "failed"
    assert record["failure_reason"] == "RuntimeError"
    assert record["failure_category"] == "unexpected_failure"

    # The complete state must survive a separate database read.
    restored = client.get(path)

    assert restored.status_code == 200
    assert restored.json()["status"] == "assessed"
    assert restored.json()["result"] == result

    assert (
        restored.json()["result"]["investigations"][0]["failure_category"]
        == "unexpected_failure"
    )

    # A failed investigation still consumes its attempt.
    repeated = client.post(f"{path}/investigate")

    assert repeated.status_code == 409

    # No evidence was fabricated or merged.
    assert (
        restored.json()["result"]["assessments"][0]["hard_constraints"][0][
            "status"
        ]
        == "unknown"
    )