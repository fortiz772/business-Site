from __future__ import annotations

from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user_id, get_db
from app.config import get_settings
from app.models.enums import Channel, DestinationType
from app.models.notification import NotificationDelivery, NotificationEvent
from app.services import destination_service, notification_service, preference_service, settings_service
from app.services.destination_service import DestinationError
from app.services.notification_service import NotificationError

router = APIRouter(prefix="/notifications", tags=["notifications"])


# ---- Destinations -----------------------------------------------------

class AddDestinationIn(BaseModel):
    destination_type: DestinationType
    value: str


class VerifyDestinationIn(BaseModel):
    code: str


@router.post("/destinations")
def add_destination(body: AddDestinationIn, db: Session = Depends(get_db), user_id: str = Depends(get_current_user_id)):
    dest, code = destination_service.add_destination(
        db, user_id=user_id, destination_type=body.destination_type, plaintext_value=body.value
    )
    destination_service.deliver_verification_code(dest, code=code)
    response: dict[str, Any] = {"destination_id": dest.id, "display_hint": dest.display_hint, "status": dest.status}
    if get_settings().environment in {"local", "test"}:
        # Dev convenience only — never present in hosted mode's response.
        response["dev_only_code"] = code
    return response


@router.post("/destinations/{destination_id}/verify")
def verify_destination(
    destination_id: str, body: VerifyDestinationIn, db: Session = Depends(get_db), user_id: str = Depends(get_current_user_id)
):
    try:
        dest = destination_service.verify_destination(db, user_id=user_id, destination_id=destination_id, code=body.code)
    except DestinationError as exc:
        raise HTTPException(400, str(exc)) from exc
    return {"destination_id": dest.id, "status": dest.status}


@router.post("/destinations/{destination_id}/revoke")
def revoke_destination(destination_id: str, db: Session = Depends(get_db), user_id: str = Depends(get_current_user_id)):
    try:
        dest = destination_service.revoke_destination(db, user_id=user_id, destination_id=destination_id)
    except DestinationError as exc:
        raise HTTPException(404, str(exc)) from exc
    return {"destination_id": dest.id, "status": dest.status}


@router.delete("/destinations/{destination_id}")
def delete_destination(destination_id: str, db: Session = Depends(get_db), user_id: str = Depends(get_current_user_id)):
    try:
        destination_service.delete_destination(db, user_id=user_id, destination_id=destination_id)
    except DestinationError as exc:
        raise HTTPException(404, str(exc)) from exc
    return {"deleted": True}


@router.get("/destinations")
def list_destinations(db: Session = Depends(get_db), user_id: str = Depends(get_current_user_id)):
    from app.models.destination import NotificationDestination

    rows = db.execute(select(NotificationDestination).where(NotificationDestination.user_id == user_id)).scalars().all()
    return [
        {"id": r.id, "destination_type": r.destination_type, "display_hint": r.display_hint, "status": r.status,
         "is_paused": r.is_paused}
        for r in rows
    ]


# ---- Settings -----------------------------------------------------

class SettingsUpdateIn(BaseModel):
    timezone: Optional[str] = None
    quiet_hours_start: Optional[str] = None
    quiet_hours_end: Optional[str] = None
    sms_enabled: Optional[bool] = None
    allow_sensitive_email_content: Optional[bool] = None
    max_sms_per_day: Optional[int] = None
    max_email_per_day: Optional[int] = None
    min_severity_for_immediate: Optional[str] = None
    morning_brief_time: Optional[str] = None
    evening_brief_time: Optional[str] = None
    weekly_review_day_time: Optional[str] = None
    event_channel_map: Optional[dict[str, Any]] = None
    all_notifications_paused: Optional[bool] = None
    paused_channels: Optional[list[str]] = None


@router.get("/settings")
def get_settings_route(db: Session = Depends(get_db), user_id: str = Depends(get_current_user_id)):
    settings = settings_service.get_or_create_settings(db, user_id=user_id)
    return {k: v for k, v in settings.__dict__.items() if not k.startswith("_")}


@router.put("/settings")
def update_settings_route(
    body: SettingsUpdateIn, db: Session = Depends(get_db), user_id: str = Depends(get_current_user_id)
):
    updates = {k: v for k, v in body.model_dump().items() if v is not None}
    settings = settings_service.update_settings(db, user_id=user_id, updates=updates)
    return {k: v for k, v in settings.__dict__.items() if not k.startswith("_")}


@router.post("/pause-all")
def pause_all(db: Session = Depends(get_db), user_id: str = Depends(get_current_user_id)):
    settings_service.update_settings(db, user_id=user_id, updates={"all_notifications_paused": True})
    return {"paused": True}


@router.post("/resume-all")
def resume_all(db: Session = Depends(get_db), user_id: str = Depends(get_current_user_id)):
    settings_service.update_settings(db, user_id=user_id, updates={"all_notifications_paused": False})
    return {"paused": False}


class PauseChannelIn(BaseModel):
    channel: Channel


@router.post("/pause-channel")
def pause_channel(body: PauseChannelIn, db: Session = Depends(get_db), user_id: str = Depends(get_current_user_id)):
    settings = settings_service.get_or_create_settings(db, user_id=user_id)
    paused = set(settings.paused_channels)
    paused.add(body.channel.value)
    settings_service.update_settings(db, user_id=user_id, updates={"paused_channels": list(paused)})
    return {"paused_channels": list(paused)}


@router.post("/resume-channel")
def resume_channel(body: PauseChannelIn, db: Session = Depends(get_db), user_id: str = Depends(get_current_user_id)):
    settings = settings_service.get_or_create_settings(db, user_id=user_id)
    paused = set(settings.paused_channels)
    paused.discard(body.channel.value)
    settings_service.update_settings(db, user_id=user_id, updates={"paused_channels": list(paused)})
    return {"paused_channels": list(paused)}


# ---- Test sends / delivery history / retry -----------------------------------------------------

class SendTestIn(BaseModel):
    destination_id: str
    channel: Channel


@router.post("/test")
def send_test(body: SendTestIn, db: Session = Depends(get_db), user_id: str = Depends(get_current_user_id)):
    try:
        delivery = notification_service.send_test_notification(
            db, user_id=user_id, destination_id=body.destination_id, channel=body.channel
        )
    except NotificationError as exc:
        raise HTTPException(400, str(exc)) from exc
    return {"delivery_id": delivery.id, "status": delivery.delivery_status, "is_test": delivery.is_test}


@router.get("/deliveries")
def list_deliveries(
    status: Optional[str] = None, db: Session = Depends(get_db), user_id: str = Depends(get_current_user_id)
):
    stmt = (
        select(NotificationDelivery, NotificationEvent)
        .join(NotificationEvent, NotificationEvent.id == NotificationDelivery.event_id)
        .where(NotificationEvent.user_id == user_id)
        .order_by(NotificationDelivery.created_at.desc())
        .limit(200)
    )
    if status:
        stmt = stmt.where(NotificationDelivery.delivery_status == status)
    rows = db.execute(stmt).all()
    return [
        {
            "delivery_id": d.id,
            "event_title": e.title,
            "channel": d.channel,
            "delivery_status": d.delivery_status,
            "retry_count": d.retry_count,
            "last_error": d.last_error,
            "sent_at": d.sent_at.isoformat() if d.sent_at else None,
            "is_test": d.is_test,
        }
        for d, e in rows
    ]


@router.get("/inbox")
def inbox(db: Session = Depends(get_db), user_id: str = Depends(get_current_user_id)):
    stmt = (
        select(NotificationDelivery, NotificationEvent)
        .join(NotificationEvent, NotificationEvent.id == NotificationDelivery.event_id)
        .where(NotificationEvent.user_id == user_id, NotificationDelivery.channel == Channel.IN_APP.value)
        .order_by(NotificationEvent.created_at.desc())
        .limit(100)
    )
    rows = db.execute(stmt).all()
    return [
        {
            "event_id": e.id,
            "event_type": e.event_type,
            "severity": e.severity,
            "title": e.title,
            "short_summary": e.short_summary,
            "dashboard_url": e.dashboard_url,
            "created_at": e.created_at.isoformat(),
            "delivery_status": d.delivery_status,
        }
        for d, e in rows
    ]


@router.post("/deliveries/{delivery_id}/retry")
def retry_delivery(delivery_id: str, db: Session = Depends(get_db), user_id: str = Depends(get_current_user_id)):
    try:
        delivery = notification_service.retry_delivery(db, delivery_id)
    except NotificationError as exc:
        raise HTTPException(404, str(exc)) from exc
    return {"delivery_id": delivery.id, "status": delivery.delivery_status}


class DeliveryCallbackIn(BaseModel):
    provider_message_id: str
    status: str
    receipt: dict[str, Any] = {}


@router.post("/delivery-callback")
def delivery_callback(body: DeliveryCallbackIn, db: Session = Depends(get_db)):
    """Webhook target for provider delivery-status callbacks (e.g. Twilio
    status callbacks). Provider signature verification happens in the
    provider-specific webhook adapter before this is called in hosted mode."""
    delivery = notification_service.record_delivery_callback(
        db, provider_message_id=body.provider_message_id, status=body.status, receipt=body.receipt
    )
    if delivery is None:
        raise HTTPException(404, "delivery_not_found")
    return {"delivery_id": delivery.id, "status": delivery.delivery_status}


# ---- Preference learning -----------------------------------------------------

class ProposeRuleIn(BaseModel):
    feedback_text: str


@router.post("/preferences/propose")
def propose_preference(body: ProposeRuleIn, db: Session = Depends(get_db), user_id: str = Depends(get_current_user_id)):
    rule = preference_service.propose_rule_from_feedback(db, user_id=user_id, feedback_text=body.feedback_text)
    return {"id": rule.id, "description": rule.human_readable_description, "status": rule.status, "proposed_rule": rule.proposed_rule}


@router.get("/preferences")
def list_preferences(db: Session = Depends(get_db), user_id: str = Depends(get_current_user_id)):
    rules = preference_service.list_rules(db, user_id=user_id)
    return [
        {"id": r.id, "description": r.human_readable_description, "status": r.status, "proposed_rule": r.proposed_rule}
        for r in rules
    ]


class ConfirmRuleIn(BaseModel):
    expires_in_days: Optional[int] = None


@router.post("/preferences/{rule_id}/confirm")
def confirm_preference(
    rule_id: str, body: ConfirmRuleIn, db: Session = Depends(get_db), user_id: str = Depends(get_current_user_id)
):
    try:
        rule = preference_service.confirm_rule(db, user_id=user_id, rule_id=rule_id, expires_in_days=body.expires_in_days)
    except ValueError as exc:
        raise HTTPException(404, str(exc)) from exc
    return {"id": rule.id, "status": rule.status}


class SetRuleStatusIn(BaseModel):
    status: str


@router.patch("/preferences/{rule_id}")
def set_preference_status(
    rule_id: str, body: SetRuleStatusIn, db: Session = Depends(get_db), user_id: str = Depends(get_current_user_id)
):
    try:
        rule = preference_service.set_rule_status(db, user_id=user_id, rule_id=rule_id, status=body.status)
    except ValueError as exc:
        raise HTTPException(404, str(exc)) from exc
    return {"id": rule.id, "status": rule.status}
