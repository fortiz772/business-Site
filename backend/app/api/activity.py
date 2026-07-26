"""Project activity timeline (Section 9). Built from AuditLogEntry + Task
rows only — there is no chain-of-thought stored anywhere to leak.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user_id, get_db
from app.models.audit import AuditLogEntry
from app.models.task import Task

router = APIRouter(prefix="/activity", tags=["activity"])

_CONCISE_ACTION_LABELS = {
    "task.create": "Requirements analyzed",
    "task.transition": "Stage changed",
    "task.complete_blocked": "Completion blocked pending evidence",
    "approval.create": "Waiting for approval",
    "approval.decide": "Approval decided",
    "notification.dispatch": "Notification sent",
}


@router.get("")
def activity(db: Session = Depends(get_db), user_id: str = Depends(get_current_user_id)):
    entries = db.execute(
        select(AuditLogEntry).where(AuditLogEntry.user_id == user_id).order_by(AuditLogEntry.created_at.desc()).limit(200)
    ).scalars().all()

    tasks_by_id = {
        t.id: t for t in db.execute(select(Task).where(Task.user_id == user_id)).scalars().all()
    }

    events = []
    for e in entries:
        task = tasks_by_id.get(e.resource_id) if e.resource_type == "task" else None
        events.append(
            {
                "trace_id": e.trace_id,
                "agent_id": e.actor,
                "project_id": task.project_id if task else None,
                "task_id": e.resource_id if e.resource_type == "task" else None,
                "stage": _CONCISE_ACTION_LABELS.get(e.action, e.action),
                "outcome": e.outcome,
                "at": e.created_at.isoformat(),
                "detail": e.detail,
            }
        )
    return {"events": events}
