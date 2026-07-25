from __future__ import annotations

from datetime import datetime, timedelta

from sqlalchemy.orm import Session

from app.models.health import WorkerHeartbeat

STALE_AFTER_SECONDS = 120


def beat(db: Session, *, worker_name: str) -> None:
    hb = db.get(WorkerHeartbeat, worker_name)
    if hb is None:
        hb = WorkerHeartbeat(worker_name=worker_name)
        db.add(hb)
    hb.last_run_at = datetime.utcnow()
    db.commit()


def is_healthy(db: Session, *, worker_name: str) -> tuple[bool, str]:
    hb = db.get(WorkerHeartbeat, worker_name)
    if hb is None:
        return False, "never_run"
    age = (datetime.utcnow() - hb.last_run_at).total_seconds()
    if age > STALE_AFTER_SECONDS:
        return False, f"stale ({int(age)}s since last run)"
    return True, "ok"
