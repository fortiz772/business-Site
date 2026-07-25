from __future__ import annotations

from typing import Any, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings as get_app_settings
from app.models.enums import Channel, NotificationEventType
from app.models.preference import NotificationSettings

# Section 5 default event -> channel routing.
_DEFAULT_EVENT_CHANNELS: dict[str, list[str]] = {
    NotificationEventType.TASK_STARTED.value: [Channel.IN_APP.value],
    NotificationEventType.TASK_PROGRESS.value: [Channel.IN_APP.value],
    NotificationEventType.TASK_PARTIALLY_COMPLETED.value: [Channel.IN_APP.value, Channel.EMAIL.value],
    NotificationEventType.TASK_COMPLETED.value: [Channel.IN_APP.value, Channel.EMAIL.value],
    NotificationEventType.TASK_BLOCKED.value: [Channel.IN_APP.value, Channel.EMAIL.value],
    NotificationEventType.TASK_FAILED.value: [Channel.IN_APP.value, Channel.EMAIL.value, Channel.SMS.value],
    NotificationEventType.APPROVAL_REQUIRED.value: [Channel.IN_APP.value, Channel.EMAIL.value, Channel.SMS.value],
    NotificationEventType.APPROVAL_EXPIRED.value: [Channel.IN_APP.value, Channel.EMAIL.value],
    NotificationEventType.SECURITY_ALERT.value: [Channel.IN_APP.value, Channel.EMAIL.value, Channel.SMS.value],
    NotificationEventType.CONNECTION_EXPIRED.value: [Channel.IN_APP.value, Channel.EMAIL.value],
    NotificationEventType.DAILY_MORNING_BRIEF.value: [Channel.IN_APP.value, Channel.EMAIL.value],
    NotificationEventType.DAILY_EVENING_BRIEF.value: [Channel.IN_APP.value, Channel.EMAIL.value],
    NotificationEventType.WEEKLY_REVIEW.value: [Channel.IN_APP.value, Channel.EMAIL.value],
    NotificationEventType.PORTFOLIO_ALERT.value: [Channel.IN_APP.value, Channel.SMS.value],
    NotificationEventType.CALENDAR_CONFLICT.value: [Channel.IN_APP.value],
    NotificationEventType.PROJECT_DEPLOYED.value: [Channel.IN_APP.value, Channel.EMAIL.value, Channel.SMS.value],
    NotificationEventType.NEW_BUSINESS_LEADS.value: [Channel.IN_APP.value],
}

# SMS is opt-in per Section 5: even where the table above lists SMS (security
# alerts), it only actually applies once NotificationSettings.sms_enabled is
# True. These are the event types allowed onto SMS once enabled.
SMS_ELIGIBLE_WHEN_ENABLED = {
    NotificationEventType.TASK_FAILED.value,
    NotificationEventType.SECURITY_ALERT.value,
    NotificationEventType.TASK_COMPLETED.value,
    NotificationEventType.PROJECT_DEPLOYED.value,
    NotificationEventType.APPROVAL_REQUIRED.value,
    NotificationEventType.PORTFOLIO_ALERT.value,
}


def get_or_create_settings(db: Session, *, user_id: str) -> NotificationSettings:
    existing = db.execute(
        select(NotificationSettings).where(NotificationSettings.user_id == user_id)
    ).scalar_one_or_none()
    if existing:
        return existing

    app_settings = get_app_settings()
    settings = NotificationSettings(
        user_id=user_id,
        quiet_hours_start=app_settings.default_quiet_hours_start,
        quiet_hours_end=app_settings.default_quiet_hours_end,
        max_sms_per_day=app_settings.default_sms_daily_limit,
        max_email_per_day=app_settings.default_email_daily_limit,
        event_channel_map=dict(_DEFAULT_EVENT_CHANNELS),
    )
    db.add(settings)
    db.flush()
    return settings


def update_settings(db: Session, *, user_id: str, updates: dict[str, Any]) -> NotificationSettings:
    settings = get_or_create_settings(db, user_id=user_id)
    for key, value in updates.items():
        if hasattr(settings, key):
            setattr(settings, key, value)
    db.flush()
    return settings


def channels_for_event(settings: NotificationSettings, event_type: str) -> list[Channel]:
    if settings.all_notifications_paused:
        return []
    raw = settings.event_channel_map.get(event_type, _DEFAULT_EVENT_CHANNELS.get(event_type, [Channel.IN_APP.value]))
    channels = []
    for c in raw:
        if c in settings.paused_channels:
            continue
        if c == Channel.SMS.value:
            if not settings.sms_enabled:
                continue
            if event_type not in SMS_ELIGIBLE_WHEN_ENABLED:
                continue
        channels.append(Channel(c))
    return channels
