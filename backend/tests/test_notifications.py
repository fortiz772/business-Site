"""Section 17 'Notification tests'."""
from __future__ import annotations

from datetime import datetime, timedelta

from freezegun import freeze_time

from app.models.enums import Channel, DeliveryStatus, DestinationType, Severity
from app.services import destination_service, notification_service, settings_service


def _verified_destination(db_session, user_id, dtype=DestinationType.EMAIL, value="user@example.test"):
    dest, code = destination_service.add_destination(db_session, user_id=user_id, destination_type=dtype, plaintext_value=value)
    destination_service.verify_destination(db_session, user_id=user_id, destination_id=dest.id, code=code)
    return dest


def _task_event(db_session, user_id, task_id, **overrides):
    kwargs = dict(
        user_id=user_id, event_type="TASK_COMPLETED", severity=Severity.NOTICE, agent_id="app_manager_agent",
        task_id=task_id, title="Task done", short_summary="done", dedupe_key=f"done:{task_id}",
    )
    kwargs.update(overrides)
    return notification_service.create_event(db_session, **kwargs)


def _make_task(db_session, user_id):
    from app.services import task_service

    return task_service.create_task(
        db_session, user_id=user_id, agent_id="app_manager_agent", requested_objective="x", acceptance_criteria=[]
    )


def test_email_to_unverified_address_is_rejected(db_session, user_id, mock_providers):
    # Add but do NOT verify.
    destination_service.add_destination(db_session, user_id=user_id, destination_type=DestinationType.EMAIL, plaintext_value="unverified@example.test")
    task = _make_task(db_session, user_id)
    event = _task_event(db_session, user_id, task.id)
    deliveries = notification_service.queue_deliveries(db_session, event)
    assert not any(d.channel == Channel.EMAIL.value for d in deliveries)


def test_sms_to_unverified_number_is_rejected(db_session, user_id, mock_providers):
    settings_service.update_settings(db_session, user_id=user_id, updates={"sms_enabled": True})
    destination_service.add_destination(db_session, user_id=user_id, destination_type=DestinationType.SMS, plaintext_value="+15551234567")
    task = _make_task(db_session, user_id)
    event = _task_event(db_session, user_id, task.id, event_type="TASK_FAILED", severity=Severity.URGENT)
    deliveries = notification_service.queue_deliveries(db_session, event)
    assert not any(d.channel == Channel.SMS.value for d in deliveries)


def test_agent_cannot_dynamically_change_notification_recipient(db_session, user_id):
    """There is no NotificationService function that accepts a raw
    recipient string — every send resolves destinations by user_id only."""
    import inspect

    for name in ("create_event", "queue_deliveries", "dispatch_due_deliveries"):
        sig = inspect.signature(getattr(notification_service, name))
        for pname in sig.parameters:
            assert "recipient" not in pname and "destination_value" not in pname and "to_address" not in pname


def test_duplicate_notification_is_not_sent_twice(db_session, user_id, mock_providers):
    _verified_destination(db_session, user_id)
    task = _make_task(db_session, user_id)
    event1 = _task_event(db_session, user_id, task.id)
    notification_service.queue_deliveries(db_session, event1)
    notification_service.dispatch_due_deliveries(db_session, providers=mock_providers)

    # Same dedupe_key as event1 (same task/event_type/short_summary) -> second event should not create a new active delivery.
    event2 = _task_event(db_session, user_id, task.id)
    assert event2.dedupe_key == event1.dedupe_key
    deliveries2 = notification_service.queue_deliveries(db_session, event2)
    assert deliveries2 == []


def test_quiet_hours_hold_routine_messages(db_session, user_id, mock_providers):
    settings_service.update_settings(db_session, user_id=user_id, updates={
        "quiet_hours_start": "21:00", "quiet_hours_end": "08:00", "timezone": "UTC",
    })
    task = _make_task(db_session, user_id)
    with freeze_time("2026-01-01 22:00:00"):  # inside quiet hours (UTC)
        event = _task_event(db_session, user_id, task.id, severity=Severity.NOTICE)
        deliveries = notification_service.queue_deliveries(db_session, event)
    in_app = [d for d in deliveries if d.channel == Channel.IN_APP.value][0]
    assert in_app.delivery_status == DeliveryStatus.HELD_QUIET_HOURS.value
    assert in_app.next_attempt_at > datetime(2026, 1, 1, 22, 0, 0)


def test_urgent_bypasses_quiet_hours(db_session, user_id, mock_providers):
    settings_service.update_settings(db_session, user_id=user_id, updates={
        "quiet_hours_start": "21:00", "quiet_hours_end": "08:00", "timezone": "UTC",
    })
    task = _make_task(db_session, user_id)
    with freeze_time("2026-01-01 22:00:00"):
        event = _task_event(db_session, user_id, task.id, event_type="TASK_FAILED", severity=Severity.URGENT)
        deliveries = notification_service.queue_deliveries(db_session, event)
    in_app = [d for d in deliveries if d.channel == Channel.IN_APP.value][0]
    assert in_app.delivery_status == DeliveryStatus.QUEUED.value


def test_sms_daily_limit_is_enforced(db_session, user_id, mock_providers):
    settings_service.update_settings(db_session, user_id=user_id, updates={"sms_enabled": True, "max_sms_per_day": 2})
    dest = _verified_destination(db_session, user_id, dtype=DestinationType.SMS, value="+15551234567")

    statuses = []
    for i in range(4):
        task = _make_task(db_session, user_id)
        event = _task_event(
            db_session, user_id, task.id, event_type="TASK_FAILED", severity=Severity.URGENT,
            title=f"fail {i}", short_summary=f"fail {i}", dedupe_key=f"fail-{i}",
        )
        deliveries = notification_service.queue_deliveries(db_session, event)
        sms = [d for d in deliveries if d.channel == Channel.SMS.value]
        if sms:
            statuses.append(sms[0].delivery_status)
            notification_service.dispatch_due_deliveries(db_session, providers=mock_providers)

    suppressed = [s for s in statuses if s == DeliveryStatus.SUPPRESSED_RATE_LIMIT.value]
    assert len(suppressed) >= 1  # at least the 3rd/4th should be capped at max_sms_per_day=2


def test_security_alert_bypasses_routine_cap_but_still_rate_limited(db_session, user_id, mock_providers):
    settings_service.update_settings(db_session, user_id=user_id, updates={"sms_enabled": True, "max_sms_per_day": 1})
    _verified_destination(db_session, user_id, dtype=DestinationType.SMS, value="+15551234567")

    task = _make_task(db_session, user_id)
    # First, exhaust the routine cap.
    event = _task_event(db_session, user_id, task.id, event_type="TASK_FAILED", severity=Severity.URGENT, dedupe_key="d1")
    notification_service.queue_deliveries(db_session, event)
    notification_service.dispatch_due_deliveries(db_session, providers=mock_providers)

    security_event = notification_service.create_event(
        db_session, user_id=user_id, event_type="SECURITY_ALERT", severity=Severity.SECURITY,
        title="Suspicious login", short_summary="New device login detected", dedupe_key="sec-1",
    )
    deliveries = notification_service.queue_deliveries(db_session, security_event)
    sms = [d for d in deliveries if d.channel == Channel.SMS.value]
    assert sms and sms[0].delivery_status == DeliveryStatus.QUEUED.value  # bypasses the routine (1/day) cap


def test_failed_delivery_is_retried_safely(db_session, user_id, mock_providers):
    # Frozen to a fixed daytime moment, with quiet hours pinned to UTC:
    # these tests dispatch a NOTICE-severity event, which (unlike URGENT/
    # SECURITY elsewhere in this file) is quiet-hours-gated. Left on the
    # NotificationSettings default timezone (America/New_York), noon UTC is
    # 7am Eastern — inside the default 21:00-08:00 quiet window — so without
    # pinning timezone="UTC" this would intermittently get held instead of
    # dispatched depending on the default's DST offset.
    with freeze_time("2026-01-01 12:00:00"):
        settings_service.update_settings(db_session, user_id=user_id, updates={"timezone": "UTC"})
        _verified_destination(db_session, user_id)
        task = _make_task(db_session, user_id)
        event = _task_event(db_session, user_id, task.id)
        notification_service.queue_deliveries(db_session, event)

        mock_providers["email"].force_failure = True
        notification_service.dispatch_due_deliveries(db_session, providers=mock_providers)

        from app.models.notification import NotificationDelivery
        delivery = db_session.query(NotificationDelivery).filter_by(event_id=event.id, channel="EMAIL").one()
        assert delivery.delivery_status == DeliveryStatus.QUEUED.value
        assert delivery.retry_count == 1
        assert delivery.next_attempt_at > datetime.utcnow()


def test_dead_letter_item_is_visible(db_session, user_id, mock_providers):
    with freeze_time("2026-01-01 12:00:00"):  # see comment in test_failed_delivery_is_retried_safely
        settings_service.update_settings(db_session, user_id=user_id, updates={"timezone": "UTC"})
        _verified_destination(db_session, user_id)
        task = _make_task(db_session, user_id)
        event = _task_event(db_session, user_id, task.id)
        notification_service.queue_deliveries(db_session, event)

        mock_providers["email"].force_failure = True
        from app.models.notification import NotificationDelivery
        delivery = db_session.query(NotificationDelivery).filter_by(event_id=event.id, channel="EMAIL").one()
        delivery.max_retries = 1
        db_session.flush()

        notification_service.dispatch_due_deliveries(db_session, providers=mock_providers)
        db_session.refresh(delivery)
        assert delivery.delivery_status == DeliveryStatus.DEAD_LETTER.value

        # "visible in admin UI" -> a query for dead-letter items finds it.
        dead = db_session.query(NotificationDelivery).filter_by(delivery_status=DeliveryStatus.DEAD_LETTER.value).all()
        assert delivery.id in [d.id for d in dead]


def test_sensitive_information_is_redacted(db_session, user_id, mock_providers):
    with freeze_time("2026-01-01 12:00:00"):  # see comment in test_failed_delivery_is_retried_safely
        settings_service.update_settings(db_session, user_id=user_id, updates={"timezone": "UTC"})
        _verified_destination(db_session, user_id)
        task = _make_task(db_session, user_id)
        event = _task_event(
            db_session, user_id, task.id, event_type="TASK_COMPLETED",
            detailed_summary="Client SSN is 123-45-6789 and password hunter2", contains_sensitive_information=True,
        )
        notification_service.queue_deliveries(db_session, event)
        notification_service.dispatch_due_deliveries(db_session, providers=mock_providers)

        sent = mock_providers["email"].sent
        assert sent
        assert "123-45-6789" not in sent[-1]["body_text"] or "hunter2" not in sent[-1]["body_text"]
        assert "withheld" in sent[-1]["body_text"]


def test_security_alert_is_not_silently_dropped(db_session, user_id, mock_providers):
    _verified_destination(db_session, user_id)
    event = notification_service.create_event(
        db_session, user_id=user_id, event_type="SECURITY_ALERT", severity=Severity.SECURITY,
        title="Account takeover attempt", short_summary="Blocked a suspicious sign-in", dedupe_key="sec-drop-test",
    )
    deliveries = notification_service.queue_deliveries(db_session, event)
    assert deliveries, "SECURITY_ALERT must always produce at least an in-app delivery"
    assert any(d.channel == Channel.IN_APP.value for d in deliveries)


def test_test_notification_is_clearly_labeled(db_session, user_id, mock_providers):
    dest = _verified_destination(db_session, user_id)
    delivery = notification_service.send_test_notification(
        db_session, user_id=user_id, destination_id=dest.id, channel=Channel.EMAIL, providers=mock_providers
    )
    assert delivery.is_test is True
    sent = mock_providers["email"].sent[-1]
    assert "TEST" in sent["subject"]


def test_delivery_callback_updates_status(db_session, user_id, mock_providers):
    with freeze_time("2026-01-01 12:00:00"):  # see comment in test_failed_delivery_is_retried_safely
        settings_service.update_settings(db_session, user_id=user_id, updates={"timezone": "UTC"})
        _verified_destination(db_session, user_id)
        task = _make_task(db_session, user_id)
        event = _task_event(db_session, user_id, task.id)
        notification_service.queue_deliveries(db_session, event)
        notification_service.dispatch_due_deliveries(db_session, providers=mock_providers)

        from app.models.notification import NotificationDelivery
        delivery = db_session.query(NotificationDelivery).filter_by(event_id=event.id, channel="EMAIL").one()
        assert delivery.provider_message_id is not None

        updated = notification_service.record_delivery_callback(
            db_session, provider_message_id=delivery.provider_message_id, status="DELIVERED", receipt={"carrier_ack": True}
        )
        assert updated.delivery_status == "DELIVERED"
        assert updated.provider_receipt.get("carrier_ack") is True


def test_revoked_destination_cannot_receive_messages(db_session, user_id, mock_providers):
    dest = _verified_destination(db_session, user_id)
    destination_service.revoke_destination(db_session, user_id=user_id, destination_id=dest.id)

    task = _make_task(db_session, user_id)
    event = _task_event(db_session, user_id, task.id)
    deliveries = notification_service.queue_deliveries(db_session, event)
    assert not any(d.channel == Channel.EMAIL.value for d in deliveries)
