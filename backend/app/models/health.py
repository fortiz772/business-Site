from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


class WorkerHeartbeat(Base):
    """Written by the notification worker loop every cycle. `/ready` treats
    a stale heartbeat as the worker being down — Section 14: "Do not report
    the system healthy if required workers or the queue are down."
    """

    __tablename__ = "worker_heartbeats"

    worker_name: Mapped[str] = mapped_column(String, primary_key=True)
    last_run_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
