from __future__ import annotations

import uuid
from datetime import datetime, time
from typing import Any, Optional

from sqlalchemy import JSON, Boolean, DateTime, Float, Integer, String, Time
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


def _uuid() -> str:
    return str(uuid.uuid4())


class NotificationSettings(Base):
    """Per-user global notification policy (Section 4/5 defaults, editable)."""

    __tablename__ = "notification_settings"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(String, unique=True, index=True)

    timezone: Mapped[str] = mapped_column(String, default="America/New_York")
    quiet_hours_start: Mapped[str] = mapped_column(String, default="21:00")
    quiet_hours_end: Mapped[str] = mapped_column(String, default="08:00")

    sms_enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    allow_sensitive_email_content: Mapped[bool] = mapped_column(Boolean, default=False)
    max_sms_per_day: Mapped[int] = mapped_column(Integer, default=5)
    max_email_per_day: Mapped[int] = mapped_column(Integer, default=50)
    min_severity_for_immediate: Mapped[str] = mapped_column(String, default="ACTION_REQUIRED")

    morning_brief_time: Mapped[str] = mapped_column(String, default="07:30")
    evening_brief_time: Mapped[str] = mapped_column(String, default="18:00")
    weekly_review_day_time: Mapped[str] = mapped_column(String, default="SUN:09:00")

    # event_type -> list[Channel]
    event_channel_map: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)

    all_notifications_paused: Mapped[bool] = mapped_column(Boolean, default=False)
    paused_channels: Mapped[list[str]] = mapped_column(JSON, default=list)

    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class NotificationPreferenceRule(Base):
    """A learned preference, proposed from user feedback (Section 8).

    Never auto-activates: `status` starts PROPOSED and only the user
    confirming via the settings UI moves it to ACTIVE.
    """

    __tablename__ = "notification_preference_rules"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(String, index=True)

    source_feedback_text: Mapped[str] = mapped_column(String)
    proposed_rule: Mapped[dict[str, Any]] = mapped_column(JSON)  # structured condition/action
    human_readable_description: Mapped[str] = mapped_column(String)

    status: Mapped[str] = mapped_column(String, default="PROPOSED")  # PROPOSED/ACTIVE/PAUSED/EXPIRED/DELETED

    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    confirmed_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    expires_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
