from __future__ import annotations

import uuid
from datetime import datetime
from typing import Optional

from sqlalchemy import JSON, Boolean, DateTime, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


def _uuid() -> str:
    return str(uuid.uuid4())


class ServiceConnection(Base):
    """Least-privilege connection record for one external provider.

    Read defaults on, write defaults off; standing authority expires by
    default (Section 13). Cross-agent authorization is enforced by checking
    `owner_agent_id` outside the model, never by trusting model output.
    """

    __tablename__ = "service_connections"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(String, index=True)
    owner_agent_id: Mapped[str] = mapped_column(String)  # only this agent may use it
    provider: Mapped[str] = mapped_column(String)  # e.g. "gmail", "calendar", "brokerage"

    status: Mapped[str] = mapped_column(String, default="NOT_CONNECTED")
    read_scopes: Mapped[list[str]] = mapped_column(JSON, default=list)
    write_scopes: Mapped[list[str]] = mapped_column(JSON, default=list)
    write_enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    always_allow: Mapped[bool] = mapped_column(Boolean, default=False)

    last_used_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    last_successful_sync_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    token_expires_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    standing_authority_expires_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    paused_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    revoked_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
