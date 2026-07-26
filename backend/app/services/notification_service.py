"""Deterministic Notification Service (Section 3 of the V2 addendum).

This is application infrastructure, not an autonomous agent. It only ever
sends from a NotificationEvent row that already exists in the database, to
a NotificationDestination row that already exists, is VERIFIED, belongs to
the same user_id, and is not paused/revoked. There is no code path that
accepts a raw recipient string from an agent or tool call.
"""
from __future__ import annotations

import hashlib
from datetime import datetime, timedelta
from typing import Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models.destination import NotificationDestination
from app.models.enums import Channel, DeliveryStatus, DestinationType, Severity
from app.models.notification import NotificationDelivery, NotificationEvent
from app.models.task import Task
from app.providers.base import NotificationProvider
from app.providers.in_app_provider import InAppNotificationProvider
from app.providers.mock_provider import MockNotificationProvider
from app.security.redaction import redact_text
from app.services import audit_service, destination_service, rate_limit, settings_service
from app.services.quiet_hours import QuietHoursWindow
from app.templates.email import render_generic_event_email
from app.templates.sms import render_sms

_TASK_EVENT_TYPES = {
    "TASK_STARTED",
    "TASK_PROGRESS",
    "TASK_PARTIALLY_COMPLETED",
    "TASK_COMPLETED",
    "TASK_BLOCKED",
    "TASK_FAILED",
}

_BASE_BACKOFF_SECONDS = 30
_MAX_BACKOFF_SECONDS = 3600
_DEFAULT_MAX_RETRIES = 5


class NotificationError(Exception):
    pass


def _default_dedupe_key(*, user_id: str, event_type: str, task_id: Optional[str], project_id: Optional[str],
                          short_summary: str) -> str:
    basis = f"{user_id}:{event_type}:{task_id or ''}:{project_id or ''}:{short_summary}"
    return hashlib.sha256(basis.encode()).hexdigest()


def create_event(
    db: Session,
    *,
    user_id: str,
    event_type: str,
    severity: Severity,
    title: str,
    short_summary: str,
    detailed_summary: str = "",
    evidence_summary: Optional[dict] = None,
    agent_id: Optional[str] = None,
    task_id: Optional[str] = None,
    project_id: Optional[str] = None,
    dashboard_url: str = "",
    contains_sensitive_information: bool = False,
    dedupe_key: Optional[str] = None,
    expiration_time: Optional[datetime] = None,
    scheduled_at: Optional[datetime] = None,
) -> NotificationEvent:
    if event_type in _TASK_EVENT_TYPES:
        if not task_id:
            raise NotificationError(f"{event_type} events must reference a stored task_id")
        task = db.execute(select(Task).where(Task.id == task_id, Task.user_id == user_id)).scalar_one_or_none()
        if task is None:
            raise NotificationError("cannot create a task notification for a task that is not a verified stored record")

    event = NotificationEvent(
        user_id=user_id,
        agent_id=agent_id,
        task_id=task_id,
        project_id=project_id,
        event_type=event_type,
        severity=severity.value,
        title=redact_text(title),
        short_summary=redact_text(short_summary),
        detailed_summary=redact_text(detailed_summary),
        evidence_summary=evidence_summary or {},
        dashboard_url=dashboard_url,
        contains_sensitive_information=contains_sensitive_information,
        expiration_time=expiration_time,
        scheduled_at=scheduled_at,
        dedupe_key=dedupe_key
        or _default_dedupe_key(
            user_id=user_id, event_type=event_type, task_id=task_id, project_id=project_id, short_summary=short_summary
        ),
    )
    db.add(event)
    db.flush()
    audit_service.record(
        db,
        user_id=user_id,
        actor=agent_id or "system",
        action="notification.create_event",
        resource_type="notification_event",
        resource_id=event.id,
        detail={"event_type": event_type, "severity": severity.value},
    )
    return event


def _existing_active_delivery(db: Session, *, dedupe_key: str, destination_id: str, channel: Channel) -> Optional[NotificationDelivery]:
    stmt = select(NotificationDelivery).where(
        NotificationDelivery.dedupe_key == dedupe_key,
        NotificationDelivery.destination_id == destination_id,
        NotificationDelivery.channel == channel.value,
        NotificationDelivery.delivery_status.in_(
            [
                DeliveryStatus.PENDING.value,
                DeliveryStatus.QUEUED.value,
                DeliveryStatus.HELD_QUIET_HOURS.value,
                DeliveryStatus.SENT.value,
                DeliveryStatus.DELIVERED.value,
            ]
        ),
    )
    return db.execute(stmt).scalar_one_or_none()


def queue_deliveries(db: Session, event: NotificationEvent) -> list[NotificationDelivery]:
    """Fan an event out to every verified destination/channel it's routed
    to, applying dedupe, quiet hours, and rate limits. Returns the delivery
    rows created (including any left un-queued for visibility)."""
    settings = settings_service.get_or_create_settings(db, user_id=event.user_id)
    severity = Severity(event.severity)
    channels = settings_service.channels_for_event(settings, event.event_type)

    created: list[NotificationDelivery] = []
    now = datetime.utcnow()
    quiet_window = QuietHoursWindow.from_strings(settings.quiet_hours_start, settings.quiet_hours_end, settings.timezone)

    for channel in channels:
        dest_type = DestinationType.EMAIL if channel == Channel.EMAIL else (
            DestinationType.SMS if channel == Channel.SMS else None
        )
        destinations = (
            [None]
            if channel == Channel.IN_APP
            else destination_service.list_verified_destinations(db, user_id=event.user_id, destination_type=dest_type)
        )
        if channel != Channel.IN_APP and not destinations:
            continue  # no verified destination for this channel -> nothing to queue

        for dest in destinations:
            destination_id = dest.id if dest else f"inapp:{event.user_id}"

            existing = _existing_active_delivery(db, dedupe_key=event.dedupe_key, destination_id=destination_id, channel=channel)
            if existing:
                continue  # Section 3: never send a duplicate notice for the same event+destination

            delivery_status = DeliveryStatus.QUEUED
            next_attempt_at = now

            if channel == Channel.SMS:
                since = now - timedelta(hours=24)
                sent_today = rate_limit.count_channel_sends_today(db, destination_id=destination_id, channel=channel, since=since)
                if severity == Severity.SECURITY:
                    if sent_today >= rate_limit.SECURITY_BYPASS_DAILY_CAP:
                        delivery_status = DeliveryStatus.SUPPRESSED_RATE_LIMIT
                elif sent_today >= settings.max_sms_per_day:
                    delivery_status = DeliveryStatus.SUPPRESSED_RATE_LIMIT

            if delivery_status == DeliveryStatus.QUEUED and severity not in (Severity.URGENT, Severity.SECURITY):
                if quiet_window.is_quiet_at(now):
                    if severity == Severity.ACTION_REQUIRED:
                        deadline = event.expiration_time
                        quiet_end = quiet_window.next_end_at_or_after(now)
                        if deadline is None or deadline > quiet_end:
                            delivery_status = DeliveryStatus.HELD_QUIET_HOURS
                            next_attempt_at = quiet_end
                    else:
                        delivery_status = DeliveryStatus.HELD_QUIET_HOURS
                        next_attempt_at = quiet_window.next_end_at_or_after(now)

            delivery = NotificationDelivery(
                event_id=event.id,
                destination_id=destination_id,
                channel=channel.value,
                delivery_status=delivery_status.value,
                dedupe_key=event.dedupe_key,
                next_attempt_at=next_attempt_at,
                max_retries=_DEFAULT_MAX_RETRIES,
            )
            db.add(delivery)
            created.append(delivery)

    db.flush()
    return created


def _provider_for(channel: Channel, providers: dict[str, NotificationProvider]) -> NotificationProvider:
    key = {Channel.IN_APP: "in_app", Channel.EMAIL: "email", Channel.SMS: "sms"}[channel]
    return providers[key]


def default_providers() -> dict[str, NotificationProvider]:
    app_settings = get_settings()
    mock = MockNotificationProvider()
    providers: dict[str, NotificationProvider] = {"in_app": InAppNotificationProvider(), "email": mock, "sms": mock}
    if app_settings.notification_provider == "live":
        if app_settings.gmail_enabled:
            from app.providers.gmail_provider import GmailNotificationProvider

            providers["email"] = GmailNotificationProvider()
        if app_settings.twilio_enabled:
            from app.providers.twilio_provider import TwilioSMSProvider

            providers["sms"] = TwilioSMSProvider()
    return providers


def _render_for_delivery(event: NotificationEvent, delivery: NotificationDelivery, settings) -> tuple[str, str, Optional[str]]:
    detailed = event.detailed_summary
    if event.contains_sensitive_information and not settings.allow_sensitive_email_content:
        detailed = "(sensitive content withheld — enable in Settings to include it in notifications)"

    if delivery.channel == Channel.SMS.value:
        body = render_sms(headline=event.short_summary, detail_lines=[], dashboard_url=event.dashboard_url,
                            is_test=delivery.is_test)
        return event.title, body, None

    content = render_generic_event_email(
        title=event.title, detailed_summary=detailed, dashboard_url=event.dashboard_url, is_test=delivery.is_test
    )
    return content.subject, content.text, content.html


def dispatch_due_deliveries(db: Session, *, providers: Optional[dict[str, NotificationProvider]] = None) -> int:
    providers = providers or default_providers()
    now = datetime.utcnow()

    due = db.execute(
        select(NotificationDelivery).where(
            NotificationDelivery.delivery_status.in_([DeliveryStatus.QUEUED.value, DeliveryStatus.HELD_QUIET_HOURS.value]),
            NotificationDelivery.next_attempt_at <= now,
        )
    ).scalars().all()

    dispatched = 0
    for delivery in due:
        event = db.get(NotificationEvent, delivery.event_id)
        if event is None:
            continue
        channel = Channel(delivery.channel)
        settings = settings_service.get_or_create_settings(db, user_id=event.user_id)

        destination_plaintext = "in-app"
        if channel != Channel.IN_APP:
            dest = db.get(NotificationDestination, delivery.destination_id)
            if dest is None or dest.status != "VERIFIED" or dest.is_paused:
                delivery.delivery_status = DeliveryStatus.FAILED.value
                delivery.last_error = "destination_no_longer_verified"
                continue
            destination_plaintext = destination_service.decrypt_destination_value(dest)

        subject, text, html = _render_for_delivery(event, delivery, settings)
        provider = _provider_for(channel, providers)

        result = provider.send(
            event=event,
            delivery=delivery,
            destination_plaintext=destination_plaintext,
            rendered_subject=subject,
            rendered_body_text=text,
            rendered_body_html=html,
        )

        if result.success:
            delivery.delivery_status = DeliveryStatus.SENT.value
            delivery.provider_message_id = result.provider_message_id
            delivery.provider_receipt = result.receipt
            delivery.provider_name = provider.name
            delivery.sent_at = now
            dispatched += 1
        else:
            delivery.retry_count += 1
            delivery.last_error = result.error
            if not result.retryable or delivery.retry_count >= delivery.max_retries:
                delivery.delivery_status = DeliveryStatus.DEAD_LETTER.value
            else:
                backoff = min(_BASE_BACKOFF_SECONDS * (2 ** delivery.retry_count), _MAX_BACKOFF_SECONDS)
                delivery.next_attempt_at = now + timedelta(seconds=backoff)
                delivery.delivery_status = DeliveryStatus.QUEUED.value

        db.flush()
        audit_service.record(
            db,
            user_id=event.user_id,
            actor="notification_service",
            action="notification.dispatch",
            resource_type="notification_delivery",
            resource_id=delivery.id,
            outcome="ALLOWED" if result.success else "ERROR",
            detail={"channel": channel.value, "status": delivery.delivery_status},
        )

    return dispatched


def retry_delivery(db: Session, delivery_id: str, *, providers: Optional[dict[str, NotificationProvider]] = None) -> NotificationDelivery:
    delivery = db.get(NotificationDelivery, delivery_id)
    if delivery is None:
        raise NotificationError("delivery_not_found")
    delivery.delivery_status = DeliveryStatus.QUEUED.value
    delivery.next_attempt_at = datetime.utcnow()
    db.flush()
    dispatch_due_deliveries(db, providers=providers)
    db.refresh(delivery)
    return delivery


def record_delivery_callback(db: Session, *, provider_message_id: str, status: str, receipt: Optional[dict] = None) -> Optional[NotificationDelivery]:
    delivery = db.execute(
        select(NotificationDelivery).where(NotificationDelivery.provider_message_id == provider_message_id)
    ).scalar_one_or_none()
    if delivery is None:
        return None
    delivery.delivery_status = status
    if receipt:
        delivery.provider_receipt = {**delivery.provider_receipt, **receipt}
    db.flush()
    return delivery


def send_test_notification(
    db: Session, *, user_id: str, destination_id: str, channel: Channel, providers: Optional[dict[str, NotificationProvider]] = None
) -> NotificationDelivery:
    """Admin action: 'Send test email' / 'Send test SMS'. Bypasses dedupe
    and quiet hours (a test is opt-in and immediate by definition) but still
    requires a verified destination, and the resulting message is always
    clearly labeled TEST (Section 5)."""
    dest_type = DestinationType.EMAIL if channel == Channel.EMAIL else DestinationType.SMS
    dest = destination_service.get_verified_destination(db, user_id=user_id, destination_id=destination_id)
    if dest is None or dest.destination_type != dest_type.value:
        raise NotificationError("destination_not_verified_or_wrong_type")

    # event_type "TEST_NOTIFICATION" is deliberately outside the 17 real
    # event types in Section 3 — it never needs a task_id and is never
    # routed through normal channel/quiet-hour policy.
    event = NotificationEvent(
        user_id=user_id,
        event_type="TEST_NOTIFICATION",
        severity=Severity.INFO.value,
        title="Test notification",
        short_summary="This is a test notification from your notification settings.",
        detailed_summary="This is a test notification confirming delivery to this destination works.",
        dashboard_url=get_settings().dashboard_base_url,
        dedupe_key=f"test:{user_id}:{destination_id}:{datetime.utcnow().isoformat()}",
    )
    db.add(event)
    db.flush()

    delivery = NotificationDelivery(
        event_id=event.id,
        destination_id=destination_id,
        channel=channel.value,
        delivery_status=DeliveryStatus.QUEUED.value,
        dedupe_key=event.dedupe_key,
        next_attempt_at=datetime.utcnow(),
        is_test=True,
    )
    db.add(delivery)
    db.flush()

    dispatch_due_deliveries(db, providers=providers)
    db.refresh(delivery)
    return delivery
