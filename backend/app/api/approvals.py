from __future__ import annotations

from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user_id, get_db
from app.models.approval import ApprovalRequest
from app.services import approval_service
from app.services.approval_service import ApprovalError

router = APIRouter(prefix="/approvals", tags=["approvals"])


def _serialize(a: ApprovalRequest) -> dict[str, Any]:
    return {
        "id": a.id,
        "agent_id": a.agent_id,
        "task_id": a.task_id,
        "action_type": a.action_type,
        "risk_level": a.risk_level,
        "payload": a.payload,
        "status": a.status,
        "requires_reauthentication": a.requires_reauthentication,
        "created_at": a.created_at.isoformat(),
        "expires_at": a.expires_at.isoformat(),
    }


@router.get("")
def list_approvals(status: Optional[str] = None, db: Session = Depends(get_db), user_id: str = Depends(get_current_user_id)):
    stmt = select(ApprovalRequest).where(ApprovalRequest.user_id == user_id)
    if status:
        stmt = stmt.where(ApprovalRequest.status == status)
    rows = db.execute(stmt.order_by(ApprovalRequest.created_at.desc())).scalars().all()
    return [_serialize(r) for r in rows]


@router.get("/{approval_id}")
def get_approval(approval_id: str, db: Session = Depends(get_db), user_id: str = Depends(get_current_user_id)):
    try:
        approval = approval_service.get(db, user_id=user_id, approval_id=approval_id)
    except ApprovalError as exc:
        raise HTTPException(404, str(exc)) from exc
    return _serialize(approval)


class DecideIn(BaseModel):
    approve: bool
    reauthenticated: bool = False
    current_payload: Optional[dict[str, Any]] = None


@router.post("/{approval_id}/decide")
def decide_approval(
    approval_id: str, body: DecideIn, db: Session = Depends(get_db), user_id: str = Depends(get_current_user_id)
):
    try:
        approval = approval_service.decide(
            db, user_id=user_id, approval_id=approval_id, approve=body.approve,
            reauthenticated=body.reauthenticated, current_payload=body.current_payload,
        )
    except ApprovalError as exc:
        raise HTTPException(409, str(exc)) from exc
    return _serialize(approval)


class BulkApproveIn(BaseModel):
    approval_ids: list[str]


@router.post("/bulk-approve-low-risk")
def bulk_approve(body: BulkApproveIn, db: Session = Depends(get_db), user_id: str = Depends(get_current_user_id)):
    try:
        approvals = approval_service.bulk_approve_low_risk(db, user_id=user_id, approval_ids=body.approval_ids)
    except ApprovalError as exc:
        raise HTTPException(409, str(exc)) from exc
    return [_serialize(a) for a in approvals]
