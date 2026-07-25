"""Cross-agent authorization, enforced in code, never by trusting model
output (Section 16: "Enforce cross-agent authorization outside the
model"). Every tool implementation that touches an external connection
calls `require_connection` first. Even if the Chief of Staff's routing (or
a confused/compromised prompt) tried to have the App Manager read Gmail,
this lookup fails closed because ServiceConnection.owner_agent_id won't
match — no model behavior can change that outcome.
"""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.connection import ServiceConnection
from app.models.enums import ConnectionStatus
from app.services import audit_service


class PermissionDenied(Exception):
    pass


def require_connection(
    db: Session, *, user_id: str, agent_id: str, provider: str, need_write: bool = False
) -> ServiceConnection:
    conn = db.execute(
        select(ServiceConnection).where(
            ServiceConnection.user_id == user_id,
            ServiceConnection.provider == provider,
        )
    ).scalar_one_or_none()

    if conn is None or conn.owner_agent_id != agent_id:
        audit_service.record(
            db,
            user_id=user_id,
            actor=agent_id,
            action="connection.access_denied",
            resource_type="service_connection",
            resource_id=getattr(conn, "id", None),
            outcome="DENIED",
            detail={"provider": provider, "reason": "not_owner_or_missing"},
        )
        raise PermissionDenied(f"{agent_id} is not authorized to use connection '{provider}'")

    if conn.status != ConnectionStatus.CONNECTED.value:
        audit_service.record(
            db,
            user_id=user_id,
            actor=agent_id,
            action="connection.access_denied",
            resource_type="service_connection",
            resource_id=conn.id,
            outcome="DENIED",
            detail={"provider": provider, "status": conn.status},
        )
        raise PermissionDenied(f"connection '{provider}' is {conn.status}, not usable")

    if need_write and not conn.write_enabled:
        audit_service.record(
            db,
            user_id=user_id,
            actor=agent_id,
            action="connection.write_denied",
            resource_type="service_connection",
            resource_id=conn.id,
            outcome="DENIED",
            detail={"provider": provider},
        )
        raise PermissionDenied(f"write access to '{provider}' is not enabled")

    conn.last_used_at = datetime.utcnow()
    db.flush()
    return conn
