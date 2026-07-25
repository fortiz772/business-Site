"""Notification dispatch worker loop.

Runs continuously in hosted mode (separate container/process via
docker-compose). Every cycle: dispatch due deliveries, then write a
heartbeat so /ready can tell the difference between "queue is empty" and
"worker is dead."
"""
from __future__ import annotations

import logging
import time

from app.db import SessionLocal, init_db
from app.services import heartbeat_service, notification_service

logger = logging.getLogger("acc.worker")
WORKER_NAME = "notification_dispatcher"
POLL_INTERVAL_SECONDS = 5


def run_once() -> int:
    db = SessionLocal()
    try:
        count = notification_service.dispatch_due_deliveries(db)
        db.commit()
        heartbeat_service.beat(db, worker_name=WORKER_NAME)
        return count
    finally:
        db.close()


def main() -> None:
    init_db()
    logger.info("notification worker starting, poll interval=%ss", POLL_INTERVAL_SECONDS)
    while True:
        try:
            dispatched = run_once()
            if dispatched:
                logger.info("dispatched %d notification(s)", dispatched)
        except Exception:  # noqa: BLE001
            logger.exception("worker cycle failed")
        time.sleep(POLL_INTERVAL_SECONDS)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    main()
