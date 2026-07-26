from __future__ import annotations

import hashlib
import json
from typing import Any, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.audit import AuditLogEntry
from app.security.redaction import redact_mapping


def _hash_entry(prev_hash: Optional[str], payload: dict[str, Any]) -> str:
    blob = json.dumps({"prev": prev_hash, "payload": payload}, sort_keys=True, default=str)
    return hashlib.sha256(blob.encode()).hexdigest()


def record(
    db: Session,
    *,
    user_id: str,
    actor: str,
    action: str,
    resource_type: str,
    resource_id: Optional[str] = None,
    outcome: str = "ALLOWED",
    detail: Optional[dict[str, Any]] = None,
    trace_id: Optional[str] = None,
) -> AuditLogEntry:
    safe_detail = redact_mapping(detail or {})

    last = db.execute(
        select(AuditLogEntry).order_by(AuditLogEntry.created_at.desc()).limit(1)
    ).scalar_one_or_none()
    prev_hash = last.entry_hash if last else None

    entry_payload = {
        "user_id": user_id,
        "actor": actor,
        "action": action,
        "resource_type": resource_type,
        "resource_id": resource_id,
        "outcome": outcome,
        "detail": safe_detail,
        "trace_id": trace_id,
    }
    entry = AuditLogEntry(
        **entry_payload,
        prev_hash=prev_hash,
        entry_hash=_hash_entry(prev_hash, entry_payload),
    )
    db.add(entry)
    db.flush()
    return entry
