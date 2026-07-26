from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.deps import get_current_user_id, get_db

router = APIRouter(prefix="/chief-of-staff", tags=["chief-of-staff"])


class ChatIn(BaseModel):
    message: str


@router.post("/chat")
async def chat(body: ChatIn, db: Session = Depends(get_db), user_id: str = Depends(get_current_user_id)):
    import os

    if not os.environ.get("OPENAI_API_KEY"):
        raise HTTPException(
            503,
            "Chief of Staff chat requires OPENAI_API_KEY to be configured. The deterministic /today, "
            "/notifications, and /approvals endpoints work without it.",
        )
    from app.agents.orchestrator import run_chief_of_staff

    reply = await run_chief_of_staff(db, user_id=user_id, message=body.message)
    return {"reply": reply}
