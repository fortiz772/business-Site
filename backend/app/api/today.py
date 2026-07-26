"""The Today screen's backing endpoint.

Deliberately built from the same deterministic aggregation functions the
Chief of Staff's own tools use (app/agents/chief_of_staff.py) rather than a
live model call, so /today works even without OPENAI_API_KEY configured
and always reflects verified stored records.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.agents.chief_of_staff import (
    get_unified_status_impl,
    list_pending_approvals_impl,
    unified_daily_priority_list_impl,
)
from app.api.deps import get_current_user_id, get_db

router = APIRouter(prefix="/today", tags=["today"])


@router.get("")
def today(db: Session = Depends(get_db), user_id: str = Depends(get_current_user_id)):
    board = get_unified_status_impl(db, user_id=user_id)
    priorities = unified_daily_priority_list_impl(db, user_id=user_id, limit=3)
    approvals = list_pending_approvals_impl(db, user_id=user_id)
    return {
        "top_priorities": priorities["top_priorities"],
        "pending_approvals": approvals["pending_approvals"],
        "completed_since_last_visit": board["completed"],
        "currently_running": board["running"],
        "failures_or_blockers": board["blocked"] + board["failed"],
    }
