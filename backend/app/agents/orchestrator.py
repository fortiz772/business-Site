from __future__ import annotations

import uuid

from sqlalchemy.orm import Session

from agents import Runner

from app.agents.chief_of_staff import AGENT_ID, chief_of_staff_agent
from app.agents.context import SpecialistContext


async def run_chief_of_staff(db: Session, *, user_id: str, message: str) -> str:
    """Entry point the API layer calls for a Chief-of-Staff conversation
    turn. Requires OPENAI_API_KEY to be configured; this function performs
    a live model call and is intentionally not exercised by the unit test
    suite (see tests/ for why: the safety properties that matter — task
    completion integrity, notification delivery rules, approval gating,
    cross-agent permission boundaries — are all enforced in plain Python
    service code that runs regardless of what any model decides, and those
    are tested directly and deterministically instead).
    """
    context = SpecialistContext(db=db, user_id=user_id, agent_id=AGENT_ID, trace_id=str(uuid.uuid4()))
    result = await Runner.run(chief_of_staff_agent, message, context=context)
    return result.final_output
