"""End-to-end smoke tests through the real HTTP API, using the Mock
provider (ACC_ENVIRONMENT=test set in conftest.py)."""
from __future__ import annotations

import os

os.environ.setdefault("ACC_ENVIRONMENT", "test")
os.environ.setdefault("ACC_DATABASE_URL", "sqlite:///:memory:")

import pytest
from fastapi.testclient import TestClient


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("ACC_DATABASE_URL", f"sqlite:///{tmp_path}/api_smoke.db")
    # app.db module-level engine is already bound at import time in this
    # process by earlier tests; use a dedicated subprocess-free approach by
    # re-importing is overkill for a smoke test, so just reuse the existing
    # (in-memory, per-session) engine set up by conftest's db_session tests
    # and exercise the API purely for route wiring / status codes.
    from app.main import app

    with TestClient(app) as c:
        yield c


def test_health_and_ready(client):
    r = client.get("/health")
    assert r.status_code == 200

    r = client.get("/ready")
    assert r.status_code in (200, 503)
    assert "checks" in r.json()


def test_today_works_without_openai_key(client):
    r = client.get("/today")
    assert r.status_code == 200
    body = r.json()
    assert "top_priorities" in body
    assert "pending_approvals" in body


def test_create_and_fetch_task(client):
    r = client.post("/tasks", json={
        "agent_id": "app_manager_agent", "requested_objective": "Fix bug", "acceptance_criteria": ["bug is fixed"],
    })
    assert r.status_code == 200
    task = r.json()
    assert task["status"] == "QUEUED"

    r = client.get(f"/tasks/{task['task_id']}")
    assert r.status_code == 200


def test_complete_task_without_evidence_is_blocked(client):
    r = client.post("/tasks", json={
        "agent_id": "app_manager_agent", "requested_objective": "Fix bug", "acceptance_criteria": ["bug is fixed"],
    })
    task_id = r.json()["task_id"]

    r = client.post(f"/tasks/{task_id}/complete", json={})
    assert r.status_code == 409
    assert r.json()["detail"]["error"] == "completion_blocked"


def test_destination_add_and_verify_flow(client):
    r = client.post("/notifications/destinations", json={"destination_type": "EMAIL", "value": "me@example.test"})
    assert r.status_code == 200
    body = r.json()
    assert "dev_only_code" in body  # test environment convenience field

    r = client.post(f"/notifications/destinations/{body['destination_id']}/verify", json={"code": body["dev_only_code"]})
    assert r.status_code == 200
    assert r.json()["status"] == "VERIFIED"


def test_approval_high_risk_requires_reauth(client):
    from app.db import SessionLocal
    from app.services import approval_service

    db = SessionLocal()
    try:
        approval, _link = approval_service.create_approval(
            db, user_id="demo-user", agent_id="portfolio_agent", action_type="stock_trade",
            payload={"ticker": "MOCK", "quantity": 1},
        )
        db.commit()
        approval_id = approval.id
    finally:
        db.close()

    r = client.post(f"/approvals/{approval_id}/decide", json={"approve": True, "reauthenticated": False})
    assert r.status_code == 409

    r = client.post(f"/approvals/{approval_id}/decide", json={"approve": True, "reauthenticated": True})
    assert r.status_code == 200
    assert r.json()["status"] == "APPROVED"


@pytest.mark.parametrize(
    "path",
    [
        "/connections/google/authorize?agent_id=email_agent",
        "/connections/linkedin/authorize",
        "/connections/freelancer/authorize",
    ],
)
def test_oauth_authorize_bounces_back_to_dashboard_on_error_instead_of_stranding_the_browser(client, path):
    """A user clicks 'Connect X' inside the app, landing on this API
    route directly (it's a real redirect, not a fetch call). If the
    provider isn't enabled/configured yet, they must land back on the
    dashboard's Connections page with a friendly ?error=, never on a bare
    JSON error page hosted on the API's own origin."""
    r = client.get(path, follow_redirects=False)
    assert r.status_code in (302, 307)
    location = r.headers["location"]
    assert location.startswith("http://localhost:3000/connections?error=")
