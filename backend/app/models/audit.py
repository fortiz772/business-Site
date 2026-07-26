from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Optional

from sqlalchemy import JSON, DateTime, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


def _uuid() -> str:
    return str(uuid.uuid4())


class AuditLogEntry(Base):
    """Append-only, tamper-evident-ish (hash-chained) audit trail.

    Every external write, approval decision, and permission check goes
    through app/services/audit_service.py so there is a complete record
    (Section 16: "Keep a complete audit record").
    """

    __tablename__ = "audit_log"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(String, index=True)
    actor: Mapped[str] = mapped_column(String)  # agent_id or "system" or "user"
    action: Mapped[str] = mapped_column(String)
    resource_type: Mapped[str] = mapped_column(String)
    resource_id: Mapped[Optional[str]] = mapped_column(String, nullable=True)
    outcome: Mapped[str] = mapped_column(String)  # ALLOWED, DENIED, ERROR
    detail: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    trace_id: Mapped[Optional[str]] = mapped_column(String, nullable=True)

    prev_hash: Mapped[Optional[str]] = mapped_column(String, nullable=True)
    entry_hash: Mapped[str] = mapped_column(String)

    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
