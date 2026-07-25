"""Verified destination management (Section 4).

Destinations must be verified before use, must belong to the requesting
user, and agents must never be able to change which destination a
notification goes to — that's why NotificationService only ever looks up
destinations by (user_id, status=VERIFIED), never accepts a destination
string from agent/tool call arguments.
"""
from __future__ import annotations

import hashlib
import os
import secrets
from datetime import datetime, timedelta
from types import SimpleNamespace
from typing import Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.destination import NotificationDestination
from app.models.enums import DestinationStatus, DestinationType
from app.security.secrets import decrypt_value, display_hint_for_email, display_hint_for_phone, encrypt_value
from app.services import audit_service


class DestinationError(Exception):
    pass


def _hash_code(code: str) -> str:
    return hashlib.sha256(code.encode()).hexdigest()


def add_destination(
    db: Session, *, user_id: str, destination_type: DestinationType, plaintext_value: str
) -> tuple[NotificationDestination, str]:
    """Creates a PENDING_VERIFICATION destination and returns (row, plaintext
    verification code) — the code is the only place the code appears in
    plaintext; callers must deliver it out-of-band (e.g. actually email/text
    it) and never log it.
    """
    hint = (
        display_hint_for_email(plaintext_value)
        if destination_type == DestinationType.EMAIL
        else display_hint_for_phone(plaintext_value)
    )
    code = f"{secrets.randbelow(1_000_000):06d}"

    dest = NotificationDestination(
        user_id=user_id,
        destination_type=destination_type.value,
        encrypted_value=encrypt_value(plaintext_value),
        display_hint=hint,
        status=DestinationStatus.PENDING_VERIFICATION.value,
        verification_code_hash=_hash_code(code),
        verification_expires_at=datetime.utcnow() + timedelta(minutes=15),
    )
    db.add(dest)
    db.flush()
    audit_service.record(
        db,
        user_id=user_id,
        actor="user",
        action="destination.add",
        resource_type="notification_destination",
        resource_id=dest.id,
        detail={"destination_type": destination_type.value, "display_hint": hint},
    )
    return dest, code


def verify_destination(db: Session, *, user_id: str, destination_id: str, code: str) -> NotificationDestination:
    dest = db.execute(
        select(NotificationDestination).where(
            NotificationDestination.id == destination_id, NotificationDestination.user_id == user_id
        )
    ).scalar_one_or_none()
    if dest is None:
        raise DestinationError("destination_not_found")
    if dest.status == DestinationStatus.VERIFIED.value:
        return dest
    if dest.verification_expires_at and dest.verification_expires_at < datetime.utcnow():
        raise DestinationError("verification_code_expired")
    if dest.verification_attempts >= 5:
        raise DestinationError("too_many_verification_attempts")

    dest.verification_attempts += 1
    if _hash_code(code) != dest.verification_code_hash:
        db.flush()
        raise DestinationError("verification_code_incorrect")

    dest.status = DestinationStatus.VERIFIED.value
    dest.verified_at = datetime.utcnow()
    dest.verification_code_hash = None
    db.flush()
    audit_service.record(
        db,
        user_id=user_id,
        actor="user",
        action="destination.verify",
        resource_type="notification_destination",
        resource_id=dest.id,
    )
    return dest


def revoke_destination(db: Session, *, user_id: str, destination_id: str) -> NotificationDestination:
    dest = db.execute(
        select(NotificationDestination).where(
            NotificationDestination.id == destination_id, NotificationDestination.user_id == user_id
        )
    ).scalar_one_or_none()
    if dest is None:
        raise DestinationError("destination_not_found")
    dest.status = DestinationStatus.REVOKED.value
    dest.revoked_at = datetime.utcnow()
    db.flush()
    audit_service.record(
        db,
        user_id=user_id,
        actor="user",
        action="destination.revoke",
        resource_type="notification_destination",
        resource_id=dest.id,
    )
    return dest


def delete_destination(db: Session, *, user_id: str, destination_id: str) -> None:
    dest = db.execute(
        select(NotificationDestination).where(
            NotificationDestination.id == destination_id, NotificationDestination.user_id == user_id
        )
    ).scalar_one_or_none()
    if dest is None:
        raise DestinationError("destination_not_found")
    db.delete(dest)
    db.flush()
    audit_service.record(
        db, user_id=user_id, actor="user", action="destination.delete", resource_type="notification_destination",
        resource_id=destination_id,
    )


def get_verified_destination(db: Session, *, user_id: str, destination_id: str) -> Optional[NotificationDestination]:
    dest = db.execute(
        select(NotificationDestination).where(
            NotificationDestination.id == destination_id,
            NotificationDestination.user_id == user_id,
        )
    ).scalar_one_or_none()
    if dest is None:
        return None
    if dest.status != DestinationStatus.VERIFIED.value:
        return None
    if dest.is_paused:
        return None
    return dest


def list_verified_destinations(
    db: Session, *, user_id: str, destination_type: Optional[DestinationType] = None
) -> list[NotificationDestination]:
    stmt = select(NotificationDestination).where(
        NotificationDestination.user_id == user_id,
        NotificationDestination.status == DestinationStatus.VERIFIED.value,
        NotificationDestination.is_paused.is_(False),
    )
    if destination_type is not None:
        stmt = stmt.where(NotificationDestination.destination_type == destination_type.value)
    return list(db.execute(stmt).scalars().all())


def decrypt_destination_value(dest: NotificationDestination) -> str:
    return decrypt_value(dest.encrypted_value)


def deliver_verification_code(dest: NotificationDestination, *, code: str, providers: Optional[dict] = None) -> None:
    """Sends the verification code directly through the channel's
    provider. This is deliberately outside the NotificationEvent/queue
    pipeline — verification is a one-off transactional message, not one of
    the 17 event types, and must reach an as-yet-unverified destination.
    """
    from app.services.notification_service import default_providers

    providers = providers or default_providers()
    provider_key = "email" if dest.destination_type == DestinationType.EMAIL.value else "sms"
    provider = providers[provider_key]

    plaintext = decrypt_value(dest.encrypted_value)
    body = f"Your verification code is {code}. It expires in 15 minutes. If you did not request this, ignore it."

    stub_event = SimpleNamespace(title="Verify this destination", contains_sensitive_information=False)
    stub_delivery = SimpleNamespace(is_test=False)

    provider.send(
        event=stub_event,  # type: ignore[arg-type]
        delivery=stub_delivery,  # type: ignore[arg-type]
        destination_plaintext=plaintext,
        rendered_subject="Verify this destination",
        rendered_body_text=body,
        rendered_body_html=f"<p>{body}</p>",
    )
