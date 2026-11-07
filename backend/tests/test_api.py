from concurrent.futures import ThreadPoolExecutor

from fastapi.testclient import TestClient

from backend.app.domain.models import RequestInput
from backend.app.main import create_app
from backend.app.persistence import SessionRepository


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
    assert client.post("/api/checkout/orders", json={}).status_code == 404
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
