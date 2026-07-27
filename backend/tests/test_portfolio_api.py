"""Portfolio REST surface: read-only summary (via Plaid) and trade
proposals that only ever create an ApprovalRequest — never an executed
trade (test_trade_execution_never_fabricates_a_fill in test_approvals.py
covers the execute-side guarantee).

app.db's engine binds once, at conftest.py's own `from app.db import Base`
(before any test module's env-var setup runs), to whatever ACC_DATABASE_URL
resolves to at that moment — in practice the on-disk sqlite default, shared
and persistent across the whole process and even across separate pytest
invocations (see app/db.py + app/config.py's `@lru_cache get_settings`).
Each test below therefore uses its own never-reused `X-User-Id` so its
"connected" / "not connected" state can never collide with another test or
a leftover row from a previous run, instead of relying on execution order
against shared mutable state.
"""
from __future__ import annotations

import os

os.environ.setdefault("ACC_ENVIRONMENT", "test")
os.environ.setdefault("ACC_DATABASE_URL", "sqlite:///:memory:")

import pytest
from fastapi.testclient import TestClient

from tests.conftest import make_connection


@pytest.fixture()
def client():
    from app.main import app

    with TestClient(app) as c:
        yield c


def _headers(user_id: str) -> dict[str, str]:
    return {"X-User-Id": user_id}


def _connect_plaid(user_id: str) -> None:
    """Idempotent: the same literal user_id is reused every time this test
    file runs against the shared, persistent sqlite file (see module
    docstring), so an unconditional insert would eventually create a
    second ServiceConnection row and a MultipleResultsFound in
    require_connection's scalar_one_or_none() query on a later run."""
    from sqlalchemy import select

    from app.db import SessionLocal
    from app.models.connection import ServiceConnection

    db = SessionLocal()
    try:
        existing = db.execute(
            select(ServiceConnection).where(ServiceConnection.user_id == user_id, ServiceConnection.provider == "plaid")
        ).scalar_one_or_none()
        if existing is None:
            make_connection(db, user_id=user_id, agent_id="portfolio_agent", provider="plaid", real=True)
            db.commit()
    finally:
        db.close()


def test_summary_reports_not_connected_when_no_plaid_connection(client):
    r = client.get("/portfolio/summary", headers=_headers("portfolio-test-not-connected"))
    assert r.status_code == 200
    body = r.json()
    assert body["connected"] is False
    assert body["holdings"] == []


def test_propose_trade_requires_a_connection(client):
    r = client.post(
        "/portfolio/trade",
        json={"ticker": "aapl", "side": "buy", "quantity": 1, "order_type": "market"},
        headers=_headers("portfolio-test-requires-connection"),
    )
    assert r.status_code == 403


def test_limit_order_requires_limit_price(client):
    r = client.post(
        "/portfolio/trade",
        json={"ticker": "AAPL", "side": "buy", "quantity": 1, "order_type": "limit"},
        headers=_headers("portfolio-test-limit-validation"),
    )
    assert r.status_code == 422


def test_summary_returns_live_holdings_when_connected(client, monkeypatch):
    user_id = "portfolio-test-live-holdings"
    _connect_plaid(user_id)
    monkeypatch.setattr(
        "app.services.plaid_client.get_investment_holdings",
        lambda access_token: {
            "holdings": [
                {
                    "account_name": "Brokerage",
                    "ticker": "MOCK",
                    "security_name": "Mock Corp",
                    "quantity": 10,
                    "institution_value": 1000.0,
                    "institution_price": 100.0,
                }
            ],
            "total_value_usd": 1000.0,
            "source": "plaid_investments_api",
        },
    )

    r = client.get("/portfolio/summary", headers=_headers(user_id))
    assert r.status_code == 200
    body = r.json()
    assert body["connected"] is True
    assert body["total_value_usd"] == 1000.0
    assert body["holdings"][0]["ticker"] == "MOCK"


def test_summary_fails_closed_when_plaid_unconfigured_but_connected(client):
    """No monkeypatch here: Plaid is disabled by default in the test
    environment, so a connected-but-misconfigured account must surface as
    a clear 503, never a silent empty portfolio or a raw 500."""
    user_id = "portfolio-test-plaid-unconfigured"
    _connect_plaid(user_id)
    r = client.get("/portfolio/summary", headers=_headers(user_id))
    assert r.status_code == 503


def test_propose_trade_only_ever_creates_an_approval(client):
    user_id = "portfolio-test-propose-trade"
    _connect_plaid(user_id)
    r = client.post(
        "/portfolio/trade",
        json={"ticker": "aapl", "side": "buy", "quantity": 3, "order_type": "market"},
        headers=_headers(user_id),
    )
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "WAITING_FOR_APPROVAL"
    assert body["payload"]["ticker"] == "AAPL"

    r2 = client.get("/approvals?status=PENDING", headers=_headers(user_id))
    assert r2.status_code == 200
    assert any(a["id"] == body["approval_id"] for a in r2.json())
