"""Notification preference learning loop (Section 8).

Feedback text is converted into a *proposed* structured rule. It never
activates on its own — opening, ignoring, or clicking a message is
explicitly never treated as consent (Section 8) — only an explicit confirm
call from the settings UI moves PROPOSED -> ACTIVE.
"""
from __future__ import annotations

import re
from datetime import datetime, timedelta
from typing import Any, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.preference import NotificationPreferenceRule
from app.services import audit_service


def propose_rule_from_feedback(db: Session, *, user_id: str, feedback_text: str) -> NotificationPreferenceRule:
    """Best-effort structured extraction from free text. Deliberately simple
    and rule-based (no LLM call here) so what gets proposed is predictable
    and auditable; a human still confirms it either way."""
    rule = _extract_structured_rule(feedback_text)

    proposal = NotificationPreferenceRule(
        user_id=user_id,
        source_feedback_text=feedback_text,
        proposed_rule=rule["condition_action"],
        human_readable_description=rule["description"],
        status="PROPOSED",
    )
    db.add(proposal)
    db.flush()
    audit_service.record(
        db,
        user_id=user_id,
        actor="system",
        action="preference.propose",
        resource_type="notification_preference_rule",
        resource_id=proposal.id,
        detail={"feedback_text": feedback_text},
    )
    return proposal


def _extract_structured_rule(text: str) -> dict[str, Any]:
    lowered = text.lower()

    if "don't text" in lowered or "do not text" in lowered or "no sms" in lowered:
        return {
            "condition_action": {"channel": "SMS", "action": "suppress", "match": lowered},
            "description": f"Stop sending SMS matching: {text!r}",
        }
    if "email me" in lowered and "deploy" in lowered:
        return {
            "condition_action": {"event_type": "PROJECT_DEPLOYED", "channel": "EMAIL", "action": "enable"},
            "description": "Always email when a project is deployed to staging.",
        }
    if "daily report" in lowered or "morning brief" in lowered or "send my" in lowered:
        time_match = re.search(r"(\d{1,2}):?(\d{2})?\s*(am|pm)?", lowered)
        time_str = time_match.group(0).strip() if time_match else "unspecified"
        return {
            "condition_action": {"event_type": "DAILY_MORNING_BRIEF", "action": "set_time", "time": time_str},
            "description": f"Send the daily morning brief at {time_str}.",
        }
    if "stock" in lowered and "%" in lowered:
        pct_match = re.search(r"(\d+(\.\d+)?)\s*%", lowered)
        pct = pct_match.group(1) if pct_match else "5"
        return {
            "condition_action": {"event_type": "PORTFOLIO_ALERT", "channel": "SMS", "action": "threshold", "min_change_pct": float(pct)},
            "description": f"Only text about stock changes above {pct}%.",
        }
    if "combine" in lowered and ("lead" in lowered or "freelance" in lowered):
        return {
            "condition_action": {"event_type": "NEW_BUSINESS_LEADS", "action": "digest", "frequency": "evening"},
            "description": "Combine freelance/business leads into one evening email.",
        }

    return {
        "condition_action": {"action": "manual_review", "raw_text": text},
        "description": f"Proposed rule from: {text!r} (needs manual review — could not auto-classify)",
    }


def confirm_rule(db: Session, *, user_id: str, rule_id: str, expires_in_days: Optional[int] = None) -> NotificationPreferenceRule:
    rule = db.execute(
        select(NotificationPreferenceRule).where(
            NotificationPreferenceRule.id == rule_id, NotificationPreferenceRule.user_id == user_id
        )
    ).scalar_one_or_none()
    if rule is None:
        raise ValueError("rule_not_found")
    rule.status = "ACTIVE"
    rule.confirmed_at = datetime.utcnow()
    if expires_in_days:
        rule.expires_at = datetime.utcnow() + timedelta(days=expires_in_days)
    db.flush()
    audit_service.record(
        db, user_id=user_id, actor="user", action="preference.confirm", resource_type="notification_preference_rule",
        resource_id=rule.id,
    )
    return rule


def set_rule_status(db: Session, *, user_id: str, rule_id: str, status: str) -> NotificationPreferenceRule:
    rule = db.execute(
        select(NotificationPreferenceRule).where(
            NotificationPreferenceRule.id == rule_id, NotificationPreferenceRule.user_id == user_id
        )
    ).scalar_one_or_none()
    if rule is None:
        raise ValueError("rule_not_found")
    rule.status = status
    db.flush()
    return rule


def list_rules(db: Session, *, user_id: str) -> list[NotificationPreferenceRule]:
    return list(
        db.execute(
            select(NotificationPreferenceRule).where(NotificationPreferenceRule.user_id == user_id)
        ).scalars().all()
    )
