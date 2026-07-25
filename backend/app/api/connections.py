"""Least-privilege connection management (Section 13).

Connecting a provider here is a stub for Phase 1 (no live OAuth
integrations are wired up — see README.md); the data model and defaults
are real: read access on, write access off, no standing authority beyond
`standing_authority_expires_at` unless the user explicitly extends it.
"""
from __future__ import annotations

from datetime import datetime, timedelta
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user_id, get_db
from app.models.connection import ServiceConnection
from app.models.enums import ConnectionStatus

router = APIRouter(prefix="/connections", tags=["connections"])


def _serialize(c: ServiceConnection) -> dict:
    return {
        "id": c.id,
        "provider": c.provider,
        "owner_agent_id": c.owner_agent_id,
        "status": c.status,
        "read_scopes": c.read_scopes,
        "write_scopes": c.write_scopes,
        "write_enabled": c.write_enabled,
        "always_allow": c.always_allow,
        "last_used_at": c.last_used_at.isoformat() if c.last_used_at else None,
        "last_successful_sync_at": c.last_successful_sync_at.isoformat() if c.last_successful_sync_at else None,
        "token_expires_at": c.token_expires_at.isoformat() if c.token_expires_at else None,
        "standing_authority_expires_at": c.standing_authority_expires_at.isoformat() if c.standing_authority_expires_at else None,
    }


@router.get("")
def list_connections(db: Session = Depends(get_db), user_id: str = Depends(get_current_user_id)):
    rows = db.execute(select(ServiceConnection).where(ServiceConnection.user_id == user_id)).scalars().all()
    return [_serialize(c) for c in rows]


class ConnectIn(BaseModel):
    provider: str
    owner_agent_id: str
    read_scopes: list[str] = []
    always_allow: bool = False
    standing_authority_days: int = 30


@router.post("/connect")
def connect(body: ConnectIn, db: Session = Depends(get_db), user_id: str = Depends(get_current_user_id)):
    existing = db.execute(
        select(ServiceConnection).where(ServiceConnection.user_id == user_id, ServiceConnection.provider == body.provider)
    ).scalar_one_or_none()
    conn = existing or ServiceConnection(user_id=user_id, provider=body.provider, owner_agent_id=body.owner_agent_id)
    conn.owner_agent_id = body.owner_agent_id
    conn.status = ConnectionStatus.CONNECTED.value
    conn.read_scopes = body.read_scopes
    conn.write_enabled = False  # Section 13: write access disabled until explicitly granted
    conn.always_allow = body.always_allow
    conn.standing_authority_expires_at = (
        datetime.utcnow() + timedelta(days=body.standing_authority_days) if body.always_allow else None
    )
    db.add(conn)
    db.flush()
    return _serialize(conn)


def _get_or_404(db: Session, user_id: str, connection_id: str) -> ServiceConnection:
    conn = db.execute(
        select(ServiceConnection).where(ServiceConnection.id == connection_id, ServiceConnection.user_id == user_id)
    ).scalar_one_or_none()
    if conn is None:
        raise HTTPException(404, "connection_not_found")
    return conn


class EnableWriteIn(BaseModel):
    write_scopes: list[str] = []


@router.post("/{connection_id}/enable-write")
def enable_write(connection_id: str, body: EnableWriteIn, db: Session = Depends(get_db), user_id: str = Depends(get_current_user_id)):
    conn = _get_or_404(db, user_id, connection_id)
    conn.write_enabled = True
    conn.write_scopes = body.write_scopes
    db.flush()
    return _serialize(conn)


@router.post("/{connection_id}/pause")
def pause(connection_id: str, db: Session = Depends(get_db), user_id: str = Depends(get_current_user_id)):
    conn = _get_or_404(db, user_id, connection_id)
    conn.status = ConnectionStatus.PAUSED.value
    conn.paused_at = datetime.utcnow()
    db.flush()
    return _serialize(conn)


@router.post("/{connection_id}/reauthorize")
def reauthorize(connection_id: str, db: Session = Depends(get_db), user_id: str = Depends(get_current_user_id)):
    conn = _get_or_404(db, user_id, connection_id)
    conn.status = ConnectionStatus.CONNECTED.value
    conn.paused_at = None
    conn.token_expires_at = datetime.utcnow() + timedelta(days=90)
    db.flush()
    return _serialize(conn)


@router.post("/{connection_id}/revoke")
def revoke(connection_id: str, db: Session = Depends(get_db), user_id: str = Depends(get_current_user_id)):
    conn = _get_or_404(db, user_id, connection_id)
    conn.status = ConnectionStatus.REVOKED.value
    conn.write_enabled = False
    conn.revoked_at = datetime.utcnow()
    db.flush()
    return _serialize(conn)
