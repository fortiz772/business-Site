from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from sqlalchemy.orm import Session


@dataclass
class SpecialistContext:
    """The minimum a specialist needs for one bounded task.

    Built fresh, per call, by the Chief of Staff orchestrator — never the
    full conversation history or another specialist's context. This is the
    concrete mechanism behind "filter handoff/tool context so each
    specialist receives only the minimum information needed" (Section 1).
    """

    db: Session
    user_id: str
    agent_id: str
    trace_id: str
    task_id: Optional[str] = None
