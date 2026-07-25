"""API-layer dependencies.

Auth note: this Phase-1 app is single-user. `get_current_user_id` reads an
`X-User-Id` header (defaulting to a fixed demo user locally) purely so the
rest of the code has a stable user_id to scope everything to. Hosted mode
MUST replace this with real session-cookie/OAuth authentication before
going anywhere near a network Twilio/Gmail credentials can reach — see
README.md "Hosted Mode security checklist".
"""
from __future__ import annotations

from typing import Iterator

from fastapi import Header
from sqlalchemy.orm import Session

from app.db import SessionLocal

DEMO_USER_ID = "demo-user"


def get_db() -> Iterator[Session]:
    db = SessionLocal()
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def get_current_user_id(x_user_id: str | None = Header(default=None)) -> str:
    return x_user_id or DEMO_USER_ID
