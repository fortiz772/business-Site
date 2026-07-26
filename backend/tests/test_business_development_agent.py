"""Business Development Agent must be honest about what each platform's
self-serve API actually supports — Freelancer is fully real, LinkedIn is
real but leads-search is genuinely unsupported, and Fiverr has no public
API at all so it stays clearly labeled mock data. See the module
docstring in app.agents.specialists.business_development_agent."""
from __future__ import annotations

from unittest.mock import patch

from app.agents.specialists.business_development_agent import scan_leads_impl, submit_bid_impl
from app.services import approval_service
from tests.conftest import make_connection


def test_freelancer_scan_reports_not_connected_without_a_real_token(db_session, user_id):
    make_connection(db_session, user_id=user_id, agent_id="business_development_agent", provider="freelancer")
    result = scan_leads_impl(db_session, user_id=user_id, agent_id="business_development_agent", platform="freelancer")
    assert result["connected"] is False
    assert result["leads"] == []


def test_linkedin_scan_honestly_reports_no_leads_api(db_session, user_id):
    make_connection(db_session, user_id=user_id, agent_id="business_development_agent", provider="linkedin", real=True)
    result = scan_leads_impl(db_session, user_id=user_id, agent_id="business_development_agent", platform="linkedin")
    assert result["leads"] == []
    assert "no" in result["message"].lower() and "leads search" in result["message"].lower() or "jobs" in result["message"].lower()


def test_fiverr_scan_is_clearly_labeled_mock(db_session, user_id):
    make_connection(db_session, user_id=user_id, agent_id="business_development_agent", provider="fiverr")
    result = scan_leads_impl(db_session, user_id=user_id, agent_id="business_development_agent", platform="fiverr")
    assert result["source"] == "mock_fiverr_provider"
    assert "no public third-party api" in result["message"].lower()


def test_freelancer_bid_submission_is_real(db_session, user_id):
    make_connection(db_session, user_id=user_id, agent_id="business_development_agent", provider="freelancer", write_enabled=True, real=True)
    approval, _link = approval_service.create_approval(
        db_session, user_id=user_id, agent_id="business_development_agent", action_type="freelancer_bid",
        payload={"platform": "freelancer", "lead_id": "42", "message": "I can build this", "price": 250.0},
    )
    approval_service.decide(db_session, user_id=user_id, approval_id=approval.id, approve=True, reauthenticated=True)

    with patch("app.services.freelancer_client.get_self_id", lambda token: 99), \
         patch("app.services.freelancer_client.place_bid", lambda token, **kw: {"id": "bid-123"}):
        result = submit_bid_impl(db_session, user_id=user_id, agent_id="business_development_agent", platform="freelancer", approval_id=approval.id)

    assert result["status"] == "COMPLETED"
    assert result["external_provider_receipts"][0]["bid_id"] == "bid-123"


def test_linkedin_post_submission_is_real(db_session, user_id):
    make_connection(db_session, user_id=user_id, agent_id="business_development_agent", provider="linkedin", write_enabled=True, real=True)
    approval, _link = approval_service.create_approval(
        db_session, user_id=user_id, agent_id="business_development_agent", action_type="linkedin_action",
        payload={"platform": "linkedin", "lead_id": "n/a", "message": "Excited to share our new product!", "price": None},
    )
    approval_service.decide(db_session, user_id=user_id, approval_id=approval.id, approve=True, reauthenticated=True)

    with patch("app.services.linkedin_client.get_member_urn", lambda token: "urn:li:person:abc"), \
         patch("app.services.linkedin_client.create_ugc_post", lambda token, **kw: {"post_id": "post-456"}):
        result = submit_bid_impl(db_session, user_id=user_id, agent_id="business_development_agent", platform="linkedin", approval_id=approval.id)

    assert result["status"] == "COMPLETED"
    assert result["external_provider_receipts"][0]["post_id"] == "post-456"


def test_fiverr_submission_is_blocked_never_fabricated(db_session, user_id):
    """Fiverr has no public API to submit to at all — this must never
    fabricate a receipt the way a fake success would."""
    make_connection(db_session, user_id=user_id, agent_id="business_development_agent", provider="fiverr", write_enabled=True)
    approval, _link = approval_service.create_approval(
        db_session, user_id=user_id, agent_id="business_development_agent", action_type="fiverr_action",
        payload={"platform": "fiverr", "lead_id": "mock-lead-1", "message": "I can help", "price": 100.0},
    )
    approval_service.decide(db_session, user_id=user_id, approval_id=approval.id, approve=True, reauthenticated=True)

    result = submit_bid_impl(db_session, user_id=user_id, agent_id="business_development_agent", platform="fiverr", approval_id=approval.id)
    assert result["status"] == "BLOCKED"
    assert result["reason"] == "fiverr_has_no_public_api"
    assert "external_provider_receipts" not in result
