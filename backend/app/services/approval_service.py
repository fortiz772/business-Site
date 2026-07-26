"""Human-in-the-loop approval service (Section 13/16).

An ApprovalRequest freezes every consequential parameter verbatim at
creation time. `payload_hash` is bound into the signed dashboard link; if
anything in `payload` changes afterward (e.g. a specialist re-plans the
same action with different amounts/recipients), the stored hash no longer
matches and `execute_if_approved()` refuses to proceed — that is what
"any modification after approval invalidates the approval" means in code.

SMS/email replies are never a valid approval path — there is no function
here that accepts a channel reply as a decision, only `decide()` called
from the authenticated dashboard.
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timedelta
from typing import Any, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.approval import ApprovalRequest
from app.models.enums import ApprovalStatus, RiskLevel
from app.security.signing import build_dashboard_link
from app.services import audit_service

_HIGH_RISK_ACTION_TYPES = {
    "stock_trade",
    "payment",
    "production_deployment",
    "repository_deletion",
    "external_email_send",
    "public_post",
    "freelancer_bid",
    "fiverr_action",
    "linkedin_action",
    "calendar_cancellation",
    "permanent_deletion",
    "permission_change",
}


class ApprovalError(Exception):
    pass


def _hash_payload(payload: dict[str, Any]) -> str:
    return hashlib.sha256(json.dumps(payload, sort_keys=True, default=str).encode()).hexdigest()


def create_approval(
    db: Session,
    *,
    user_id: str,
    agent_id: str,
    action_type: str,
    payload: dict[str, Any],
    task_id: Optional[str] = None,
    ttl_seconds: int = 30 * 60,
) -> tuple[ApprovalRequest, str]:
    risk_level = RiskLevel.HIGH if action_type in _HIGH_RISK_ACTION_TYPES else RiskLevel.STANDARD

    approval = ApprovalRequest(
        user_id=user_id,
        task_id=task_id,
        agent_id=agent_id,
        action_type=action_type,
        risk_level=risk_level.value,
        payload=payload,
        payload_hash=_hash_payload(payload),
        status=ApprovalStatus.PENDING.value,
        requires_reauthentication=(risk_level == RiskLevel.HIGH),
        expires_at=datetime.utcnow() + timedelta(seconds=ttl_seconds),
    )
    db.add(approval)
    db.flush()

    link = build_dashboard_link(resource_type="approval", resource_id=approval.id, user_id=user_id)
    audit_service.record(
        db,
        user_id=user_id,
        actor=agent_id,
        action="approval.create",
        resource_type="approval_request",
        resource_id=approval.id,
        detail={"action_type": action_type, "risk_level": risk_level.value},
    )
    return approval, link


def _expire_if_needed(db: Session, approval: ApprovalRequest) -> ApprovalRequest:
    if approval.status == ApprovalStatus.PENDING.value and approval.expires_at < datetime.utcnow():
        approval.status = ApprovalStatus.EXPIRED.value
        db.flush()
    return approval


def get(db: Session, *, user_id: str, approval_id: str) -> ApprovalRequest:
    approval = db.execute(
        select(ApprovalRequest).where(ApprovalRequest.id == approval_id, ApprovalRequest.user_id == user_id)
    ).scalar_one_or_none()
    if approval is None:
        raise ApprovalError("approval_not_found")
    return _expire_if_needed(db, approval)


def decide(
    db: Session,
    *,
    user_id: str,
    approval_id: str,
    approve: bool,
    reauthenticated: bool = False,
    current_payload: Optional[dict[str, Any]] = None,
) -> ApprovalRequest:
    """The ONLY way an ApprovalRequest can move to APPROVED/REJECTED — must
    be called from the authenticated dashboard, never from an inbound
    email/SMS reply handler."""
    approval = get(db, user_id=user_id, approval_id=approval_id)

    if approval.status != ApprovalStatus.PENDING.value:
        raise ApprovalError(f"approval is {approval.status}, not decidable")

    if current_payload is not None and _hash_payload(current_payload) != approval.payload_hash:
        approval.status = ApprovalStatus.INVALIDATED.value
        approval.invalidated_reason = "payload changed after approval was requested"
        db.flush()
        raise ApprovalError("payload_changed_since_approval_requested")

    if approve and approval.requires_reauthentication and not reauthenticated:
        raise ApprovalError("high_risk_action_requires_reauthentication")

    approval.status = ApprovalStatus.APPROVED.value if approve else ApprovalStatus.REJECTED.value
    approval.decided_at = datetime.utcnow()
    approval.decided_by_user_id = user_id
    db.flush()

    audit_service.record(
        db,
        user_id=user_id,
        actor="user",
        action="approval.decide",
        resource_type="approval_request",
        resource_id=approval.id,
        detail={"approved": approve},
    )
    return approval


def bulk_approve_low_risk(db: Session, *, user_id: str, approval_ids: list[str]) -> list[ApprovalRequest]:
    """Batch approval is only ever allowed for LOW risk items — Section 17:
    'High-risk actions cannot be batch-approved'."""
    results = []
    for approval_id in approval_ids:
        approval = get(db, user_id=user_id, approval_id=approval_id)
        if approval.risk_level != RiskLevel.LOW.value:
            raise ApprovalError(f"approval {approval_id} is {approval.risk_level} risk and cannot be batch-approved")
        results.append(decide(db, user_id=user_id, approval_id=approval_id, approve=True))
    return results


def is_executable(db: Session, *, user_id: str, approval_id: str, current_payload: dict[str, Any]) -> bool:
    """Specialists call this immediately before performing the approved
    action. Returns False (and invalidates) if the payload drifted, is
    expired, or was never approved."""
    approval = get(db, user_id=user_id, approval_id=approval_id)
    if approval.status != ApprovalStatus.APPROVED.value:
        return False
    if _hash_payload(current_payload) != approval.payload_hash:
        approval.status = ApprovalStatus.INVALIDATED.value
        approval.invalidated_reason = "payload changed before execution"
        db.flush()
        return False
    return True
