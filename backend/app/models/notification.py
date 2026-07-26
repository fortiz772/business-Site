from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Optional

from sqlalchemy import JSON, DateTime, Integer, String, Boolean
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


def _uuid() -> str:
    return str(uuid.uuid4())


class NotificationEvent(Base):
    """A verified, stored fact about something that happened.

    Only NotificationService may create these, and only from a Task/Project
    record it already has — agents cannot construct arbitrary events with
    arbitrary recipients. See Section 3 of the V2 addendum.
    """

    __tablename__ = "notification_events"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(String, index=True)
    agent_id: Mapped[Optional[str]] = mapped_column(String, nullable=True)
    task_id: Mapped[Optional[str]] = mapped_column(String, nullable=True, index=True)
    project_id: Mapped[Optional[str]] = mapped_column(String, nullable=True)

    event_type: Mapped[str] = mapped_column(String)
    severity: Mapped[str] = mapped_column(String)

    title: Mapped[str] = mapped_column(String)
    short_summary: Mapped[str] = mapped_column(String)
    detailed_summary: Mapped[str] = mapped_column(String, default="")
    evidence_summary: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    dashboard_url: Mapped[str] = mapped_column(String, default="")

    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    scheduled_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)

    contains_sensitive_information: Mapped[bool] = mapped_column(Boolean, default=False)
    expiration_time: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)

    dedupe_key: Mapped[str] = mapped_column(String, index=True)


class NotificationDelivery(Base):
    """One delivery attempt of an event to one destination/channel.

    Kept separate from NotificationEvent so provider receipts never
    contaminate the agent-authored summary, and so retries/dedupe operate on
    a per-destination basis (Section 3: "store provider delivery receipts
    separately from agent-generated summaries").
    """

    __tablename__ = "notification_deliveries"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=_uuid)
    event_id: Mapped[str] = mapped_column(String, index=True)
    destination_id: Mapped[str] = mapped_column(String, index=True)
    channel: Mapped[str] = mapped_column(String)

    delivery_status: Mapped[str] = mapped_column(String, default="PENDING")
    provider_message_id: Mapped[Optional[str]] = mapped_column(String, nullable=True)
    provider_name: Mapped[str] = mapped_column(String, default="mock")

    retry_count: Mapped[int] = mapped_column(Integer, default=0)
    max_retries: Mapped[int] = mapped_column(Integer, default=5)
    next_attempt_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)

    dedupe_key: Mapped[str] = mapped_column(String, index=True)

    sent_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    last_error: Mapped[Optional[str]] = mapped_column(String, nullable=True)

    provider_receipt: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)

    is_test: Mapped[bool] = mapped_column(Boolean, default=False)

    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
