from __future__ import annotations

import uuid
from datetime import datetime
from typing import Optional

from sqlalchemy import Boolean, DateTime, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


def _uuid() -> str:
    return str(uuid.uuid4())


class NotificationDestination(Base):
    """A verified place notifications may be sent.

    Automatic notifications may only target rows in this table with
    status == VERIFIED and owner == the requesting user_id. Nothing in the
    agent layer may write to this table directly; only the verification
    flow in app/services/destination_service.py can flip PENDING->VERIFIED.
    """

    __tablename__ = "notification_destinations"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(String, index=True)
    destination_type: Mapped[str] = mapped_column(String)  # DestinationType

    # Stored as opaque references; never logged or emitted verbatim to the
    # LLM. See app/security/secrets.py.
    encrypted_value: Mapped[str] = mapped_column(String)
    display_hint: Mapped[str] = mapped_column(String)  # e.g. "f***@g***.com", "***-***-1234"

    status: Mapped[str] = mapped_column(String, default="PENDING_VERIFICATION")
    verification_code_hash: Mapped[Optional[str]] = mapped_column(String, nullable=True)
    verification_expires_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    verification_attempts: Mapped[int] = mapped_column(default=0)

    is_paused: Mapped[bool] = mapped_column(Boolean, default=False)

    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    verified_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    revoked_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
