"""Usage tracking and deterministic limit enforcement (Section 15).

Limits are enforced here in plain application code — never by asking the
model to self-police. `check_and_reserve` is called by callers *before*
doing the metered work; if it returns False, the caller must stop, record
why (LimitBreach), and notify per the user's preferences instead of
silently exceeding the cap.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Optional

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models.usage import LimitBreach, UsageRecord


def record(db: Session, *, user_id: str, category: str, quantity: float = 1.0, estimated_cost_usd: float = 0.0,
           agent_id: Optional[str] = None) -> UsageRecord:
    row = UsageRecord(
        user_id=user_id, agent_id=agent_id, usage_date=date.today(), category=category, quantity=quantity,
        estimated_cost_usd=estimated_cost_usd,
    )
    db.add(row)
    db.flush()
    return row


def _today_total_cost(db: Session, *, user_id: str, agent_id: Optional[str] = None) -> float:
    stmt = select(func.coalesce(func.sum(UsageRecord.estimated_cost_usd), 0.0)).where(
        UsageRecord.user_id == user_id, UsageRecord.usage_date == date.today()
    )
    if agent_id:
        stmt = stmt.where(UsageRecord.agent_id == agent_id)
    return float(db.execute(stmt).scalar_one())


def _today_count(db: Session, *, user_id: str, category: str) -> int:
    stmt = select(func.count()).select_from(UsageRecord).where(
        UsageRecord.user_id == user_id, UsageRecord.usage_date == date.today(), UsageRecord.category == category
    )
    return db.execute(stmt).scalar_one()


def check_model_budget(db: Session, *, user_id: str, agent_id: str, estimated_cost_usd: float) -> tuple[bool, str]:
    settings = get_settings()
    per_user = _today_total_cost(db, user_id=user_id)
    per_agent = _today_total_cost(db, user_id=user_id, agent_id=agent_id)

    if per_user + estimated_cost_usd > settings.max_model_budget_usd_per_day:
        _breach(db, user_id=user_id, limit_name="max_model_budget_usd_per_day", agent_id=agent_id,
                reason=f"would exceed ${settings.max_model_budget_usd_per_day}/day")
        return False, "daily_model_budget_exceeded"
    if per_agent + estimated_cost_usd > settings.max_model_budget_usd_per_agent_per_day:
        _breach(db, user_id=user_id, limit_name="max_model_budget_usd_per_agent_per_day", agent_id=agent_id,
                reason=f"would exceed ${settings.max_model_budget_usd_per_agent_per_day}/day for {agent_id}")
        return False, "daily_agent_model_budget_exceeded"
    return True, "ok"


def check_scheduled_run_limit(db: Session, *, user_id: str) -> tuple[bool, str]:
    settings = get_settings()
    count = _today_count(db, user_id=user_id, category="scheduled_run")
    if count >= settings.max_scheduled_runs_per_day:
        _breach(db, user_id=user_id, limit_name="max_scheduled_runs_per_day", reason=f"{count} runs today")
        return False, "daily_scheduled_run_limit_exceeded"
    return True, "ok"


def check_concurrent_app_dev_jobs(db: Session, *, user_id: str, current_count: int) -> tuple[bool, str]:
    settings = get_settings()
    if current_count >= settings.max_concurrent_app_dev_jobs:
        _breach(db, user_id=user_id, limit_name="max_concurrent_app_dev_jobs", reason=f"{current_count} already running")
        return False, "max_concurrent_app_dev_jobs_exceeded"
    return True, "ok"


def _breach(db: Session, *, user_id: str, limit_name: str, reason: str, agent_id: Optional[str] = None) -> LimitBreach:
    row = LimitBreach(user_id=user_id, limit_name=limit_name, agent_id=agent_id, reason=reason)
    db.add(row)
    db.flush()
    return row


def summary(db: Session, *, user_id: str) -> dict:
    settings = get_settings()
    today = date.today()

    by_category = db.execute(
        select(UsageRecord.category, func.sum(UsageRecord.quantity), func.sum(UsageRecord.estimated_cost_usd))
        .where(UsageRecord.user_id == user_id, UsageRecord.usage_date == today)
        .group_by(UsageRecord.category)
    ).all()

    breaches = db.execute(
        select(LimitBreach).where(LimitBreach.user_id == user_id, LimitBreach.created_at >= datetime.combine(today, datetime.min.time()))
    ).scalars().all()

    return {
        "date": today.isoformat(),
        "by_category": [{"category": c, "quantity": float(q), "estimated_cost_usd": float(cost)} for c, q, cost in by_category],
        "limits": {
            "max_model_budget_usd_per_day": settings.max_model_budget_usd_per_day,
            "max_model_budget_usd_per_agent_per_day": settings.max_model_budget_usd_per_agent_per_day,
            "max_scheduled_runs_per_day": settings.max_scheduled_runs_per_day,
            "max_sms_per_day": settings.default_sms_daily_limit,
            "max_email_per_day": settings.default_email_daily_limit,
            "max_concurrent_app_dev_jobs": settings.max_concurrent_app_dev_jobs,
        },
        "breaches_today": [{"limit_name": b.limit_name, "reason": b.reason, "at": b.created_at.isoformat()} for b in breaches],
    }
