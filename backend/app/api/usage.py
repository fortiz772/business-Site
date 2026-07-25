from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import get_current_user_id, get_db
from app.services import usage_service

router = APIRouter(prefix="/usage", tags=["usage"])


@router.get("/summary")
def usage_summary(db: Session = Depends(get_db), user_id: str = Depends(get_current_user_id)):
    return usage_service.summary(db, user_id=user_id)
