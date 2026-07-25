"""SMS/email daily rate limiting (Section 5).

Security alerts may bypass the *routine* cap but are still rate-limited via
a separate, higher ceiling — an attacker (or a bug) flooding SECURITY_ALERT
events still can't produce unbounded SMS traffic.
"""
from __future__ import annotations

from datetime import datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.enums import Channel
from app.models.notification import NotificationDelivery

SECURITY_BYPASS_DAILY_CAP = 20


def count_channel_sends_today(db: Session, *, destination_id: str, channel: Channel, since: datetime) -> int:
    stmt = select(func.count()).select_from(NotificationDelivery).where(
        NotificationDelivery.destination_id == destination_id,
        NotificationDelivery.channel == channel.value,
        NotificationDelivery.created_at >= since,
        NotificationDelivery.delivery_status.in_(["SENT", "DELIVERED", "PENDING", "QUEUED"]),
        NotificationDelivery.is_test.is_(False),
    )
    return db.execute(stmt).scalar_one()
