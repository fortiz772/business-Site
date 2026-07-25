from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Optional

from sqlalchemy import JSON, Boolean, DateTime, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


def _uuid() -> str:
    return str(uuid.uuid4())


class ApprovalRequest(Base):
    """A pending consequential action awaiting explicit dashboard approval.

    `payload` holds every consequential parameter verbatim (Section 13). Its
    hash is bound into the signed link; any mutation after issuance
    invalidates the approval (Section 13, last line).
    """

    __tablename__ = "approval_requests"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(String, index=True)
    task_id: Mapped[Optional[str]] = mapped_column(String, nullable=True, index=True)
    agent_id: Mapped[str] = mapped_column(String)

    action_type: Mapped[str] = mapped_column(String)  # e.g. "deployment", "email_send", "stock_trade"
    risk_level: Mapped[str] = mapped_column(String, default="STANDARD")

    payload: Mapped[dict[str, Any]] = mapped_column(JSON)
    payload_hash: Mapped[str] = mapped_column(String)

    status: Mapped[str] = mapped_column(String, default="PENDING")

    requires_reauthentication: Mapped[bool] = mapped_column(Boolean, default=False)

    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    expires_at: Mapped[datetime] = mapped_column(DateTime)
    decided_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    decided_by_user_id: Mapped[Optional[str]] = mapped_column(String, nullable=True)

    invalidated_reason: Mapped[Optional[str]] = mapped_column(String, nullable=True)
