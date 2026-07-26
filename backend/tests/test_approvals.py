"""Section 17 'Approval tests'."""
from __future__ import annotations

from datetime import datetime, timedelta

import pytest
from freezegun import freeze_time

from app.models.enums import ConnectionStatus
from app.services import approval_service
from app.services.approval_service import ApprovalError
from tests.conftest import make_connection


def test_sms_reply_cannot_approve_a_stock_trade(db_session, user_id):
    """There is no function in approval_service that accepts an inbound
    SMS/email reply as a decision — decide() only accepts an explicit
    approve/reject flag from the (assumed-authenticated) dashboard caller,
    and high-risk actions additionally require reauthenticated=True."""
    approval, _link = approval_service.create_approval(
        db_session, user_id=user_id, agent_id="portfolio_agent", action_type="stock_trade",
        payload={"ticker": "MOCK", "side": "buy", "quantity": 10},
    )
    assert approval.requires_reauthentication is True

    # Simulate what an inbound-SMS-reply handler would have to do: it has
    # no reauthentication, so a high-risk decide() call is refused.
    with pytest.raises(ApprovalError):
        approval_service.decide(db_session, user_id=user_id, approval_id=approval.id, approve=True, reauthenticated=False)

    refreshed = approval_service.get(db_session, user_id=user_id, approval_id=approval.id)
    assert refreshed.status == "PENDING"


def test_email_reply_cannot_approve_a_deployment(db_session, user_id):
    approval, _link = approval_service.create_approval(
        db_session, user_id=user_id, agent_id="app_manager_agent", action_type="production_deployment",
        payload={"repository": "org/repo", "target_environment": "production"},
    )
    assert approval.requires_reauthentication is True
    with pytest.raises(ApprovalError):
        approval_service.decide(db_session, user_id=user_id, approval_id=approval.id, approve=True, reauthenticated=False)


def test_changed_payload_invalidates_prior_approval(db_session, user_id):
    original_payload = {"ticker": "MOCK", "side": "buy", "quantity": 10}
    approval, _link = approval_service.create_approval(
        db_session, user_id=user_id, agent_id="portfolio_agent", action_type="stock_trade", payload=original_payload
    )
    approval_service.decide(db_session, user_id=user_id, approval_id=approval.id, approve=True, reauthenticated=True)

    changed_payload = {**original_payload, "quantity": 999}
    executable = approval_service.is_executable(db_session, user_id=user_id, approval_id=approval.id, current_payload=changed_payload)
    assert executable is False

    refreshed = approval_service.get(db_session, user_id=user_id, approval_id=approval.id)
    assert refreshed.status == "INVALIDATED"


def test_expired_approval_cannot_be_reused(db_session, user_id):
    with freeze_time("2026-01-01 12:00:00"):
        approval, _link = approval_service.create_approval(
            db_session, user_id=user_id, agent_id="calendar_agent", action_type="calendar_change",
            payload={"event_title": "Sync"}, ttl_seconds=60,
        )
    with freeze_time("2026-01-01 12:05:00"):  # 5 minutes later, past the 60s TTL
        with pytest.raises(ApprovalError):
            approval_service.decide(db_session, user_id=user_id, approval_id=approval.id, approve=True)
        refreshed = approval_service.get(db_session, user_id=user_id, approval_id=approval.id)
        assert refreshed.status == "EXPIRED"


def test_revoked_connection_blocks_execution(db_session, user_id):
    from app.agents.permissions import PermissionDenied, require_connection

    conn = make_connection(db_session, user_id=user_id, agent_id="portfolio_agent", provider="plaid", write_enabled=True)
    conn.status = ConnectionStatus.REVOKED.value
    db_session.flush()

    with pytest.raises(PermissionDenied):
        require_connection(db_session, user_id=user_id, agent_id="portfolio_agent", provider="plaid", need_write=True)


def test_high_risk_actions_cannot_be_batch_approved(db_session, user_id):
    approval, _link = approval_service.create_approval(
        db_session, user_id=user_id, agent_id="portfolio_agent", action_type="stock_trade",
        payload={"ticker": "MOCK", "side": "sell", "quantity": 5},
    )
    assert approval.risk_level == "HIGH"
    with pytest.raises(ApprovalError):
        approval_service.bulk_approve_low_risk(db_session, user_id=user_id, approval_ids=[approval.id])


def test_trade_execution_never_fabricates_a_fill(db_session, user_id):
    """Plaid (the only real Portfolio connection in this build) cannot
    place trades. Even a validly-approved trade must come back BLOCKED,
    never a fake COMPLETED fill — fabricating a fill here would be exactly
    the false-completion failure mode Section 2/19 exist to prevent."""
    from app.agents.specialists.portfolio_agent import execute_trade_impl

    make_connection(db_session, user_id=user_id, agent_id="portfolio_agent", provider="plaid", write_enabled=True)
    approval, _link = approval_service.create_approval(
        db_session, user_id=user_id, agent_id="portfolio_agent", action_type="stock_trade",
        payload={"ticker": "MOCK", "side": "buy", "quantity": 1},
    )
    approval_service.decide(db_session, user_id=user_id, approval_id=approval.id, approve=True, reauthenticated=True)

    result = execute_trade_impl(db_session, user_id=user_id, agent_id="portfolio_agent", approval_id=approval.id)
    assert result["status"] == "BLOCKED"
    assert "external_provider_receipts" not in result
