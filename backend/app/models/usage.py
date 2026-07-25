from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Optional

from sqlalchemy import Date, DateTime, Float, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


def _uuid() -> str:
    return str(uuid.uuid4())


class UsageRecord(Base):
    """Append-only usage ledger; UsageService aggregates from this per day."""

    __tablename__ = "usage_records"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(String, index=True)
    agent_id: Mapped[Optional[str]] = mapped_column(String, nullable=True)
    usage_date: Mapped[date] = mapped_column(Date, index=True)

    category: Mapped[str] = mapped_column(String)  # model_tokens, sms, email, tool_call, scheduled_run
    quantity: Mapped[float] = mapped_column(Float, default=1.0)
    estimated_cost_usd: Mapped[float] = mapped_column(Float, default=0.0)

    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class LimitBreach(Base):
    __tablename__ = "limit_breaches"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(String, index=True)
    limit_name: Mapped[str] = mapped_column(String)
    agent_id: Mapped[Optional[str]] = mapped_column(String, nullable=True)
    reason: Mapped[str] = mapped_column(String)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
