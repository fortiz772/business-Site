"""Calendar Agent.

Reads the calendar freely (read connection); any change, and in particular
any cancellation, requires an approval showing the exact before/after
verbatim — the Chief of Staff itself is barred from touching calendar
events at all (Section 1), and even this specialist never writes without
`is_executable` confirming a still-valid approval.
"""
from __future__ import annotations

from datetime import datetime
from typing import Any, Optional

from agents import Agent, RunContextWrapper, function_tool
from sqlalchemy.orm import Session

from app.agents.context import SpecialistContext
from app.agents.model_config import specialist_model_kwargs
from app.agents.permissions import require_connection
from app.models.enums import AgentId, Severity
from app.services import approval_service, notification_service

AGENT_ID = AgentId.CALENDAR.value


def get_agenda_impl(db: Session, *, user_id: str, agent_id: str, for_date: str) -> dict[str, Any]:
    conn = require_connection(db, user_id=user_id, agent_id=agent_id, provider="calendar")

    if not conn.encrypted_access_token:
        return {
            "connected": False,
            "date": for_date,
            "events": [],
            "message": "Calendar is not connected yet — connect it from Settings > Connections.",
        }

    from googleapiclient.discovery import build

    from app.services.google_client import get_credentials

    service = build("calendar", "v3", credentials=get_credentials(db, conn), cache_discovery=False)
    time_min = f"{for_date}T00:00:00Z"
    time_max = f"{for_date}T23:59:59Z"
    result = (
        service.events()
        .list(calendarId="primary", timeMin=time_min, timeMax=time_max, singleEvents=True, orderBy="startTime")
        .execute()
    )

    events = [
        {
            "id": e["id"],
            "title": e.get("summary", "(no title)"),
            "start": e.get("start", {}).get("dateTime", e.get("start", {}).get("date")),
            "end": e.get("end", {}).get("dateTime", e.get("end", {}).get("date")),
        }
        for e in result.get("items", [])
    ]

    conn.last_used_at = datetime.utcnow()
    conn.last_successful_sync_at = datetime.utcnow()
    db.flush()
    return {"connected": True, "date": for_date, "events": events, "source": "google_calendar_api"}


def detect_conflicts_impl(db: Session, *, user_id: str, agent_id: str, for_date: str) -> dict[str, Any]:
    agenda = get_agenda_impl(db, user_id=user_id, agent_id=agent_id, for_date=for_date)
    events = agenda["events"]
    conflicts = []
    for i, a in enumerate(events):
        for b in events[i + 1 :]:
            if a["start"] < b["end"] and b["start"] < a["end"]:
                conflicts.append({"a": a["title"], "b": b["title"], "overlap": True})

    if conflicts:
        notification_service.create_event(
            db,
            user_id=user_id,
            event_type="CALENDAR_CONFLICT",
            severity=Severity.NOTICE,
            agent_id=agent_id,
            title="Calendar conflict detected",
            short_summary=f"{len(conflicts)} overlapping event(s) on {for_date}",
            detailed_summary=str(conflicts),
            dedupe_key=f"calendar_conflict:{user_id}:{for_date}",
        )
    return {"date": for_date, "conflicts": conflicts}


def request_calendar_change_impl(
    db: Session,
    *,
    user_id: str,
    agent_id: str,
    event_title: str,
    change_type: str,
    new_start: str | None,
    new_end: str | None,
    event_id: str | None = None,
) -> dict[str, Any]:
    require_connection(db, user_id=user_id, agent_id=agent_id, provider="calendar")
    payload = {
        "event_id": event_id,
        "event_title": event_title,
        "change_type": change_type,
        "new_start": new_start,
        "new_end": new_end,
    }
    action_type = "calendar_cancellation" if change_type == "cancel" else "calendar_change"
    approval, link = approval_service.create_approval(db, user_id=user_id, agent_id=agent_id, action_type=action_type, payload=payload)
    return {"status": "WAITING_FOR_APPROVAL", "approval_id": approval.id, "dashboard_url": link, "payload": payload}


def apply_calendar_change_impl(db: Session, *, user_id: str, agent_id: str, approval_id: str) -> dict[str, Any]:
    approval = approval_service.get(db, user_id=user_id, approval_id=approval_id)
    if not approval_service.is_executable(db, user_id=user_id, approval_id=approval_id, current_payload=approval.payload):
        return {"status": "BLOCKED", "reason": "approval_not_valid_or_expired_or_changed"}

    payload = approval.payload
    if not payload.get("event_id"):
        return {"status": "BLOCKED", "reason": "no_event_id_on_approval_cannot_execute_against_real_calendar"}

    conn = require_connection(db, user_id=user_id, agent_id=agent_id, provider="calendar", need_write=True)
    if not conn.encrypted_access_token:
        return {"status": "BLOCKED", "reason": "calendar_not_connected"}

    from googleapiclient.discovery import build

    from app.services.google_client import get_credentials

    service = build("calendar", "v3", credentials=get_credentials(db, conn), cache_discovery=False)

    if payload["change_type"] == "cancel":
        service.events().delete(calendarId="primary", eventId=payload["event_id"]).execute()
        receipt = {"provider": "google_calendar", "action": "deleted", "event_id": payload["event_id"]}
    else:
        body: dict[str, Any] = {}
        if payload.get("new_start"):
            body["start"] = {"dateTime": payload["new_start"]}
        if payload.get("new_end"):
            body["end"] = {"dateTime": payload["new_end"]}
        updated = service.events().patch(calendarId="primary", eventId=payload["event_id"], body=body).execute()
        receipt = {"provider": "google_calendar", "action": "updated", "event_id": updated.get("id")}

    conn.last_used_at = datetime.utcnow()
    db.flush()
    return {"status": "COMPLETED", "external_provider_receipts": [receipt]}


@function_tool(name_override="get_agenda")
def get_agenda(ctx: RunContextWrapper[SpecialistContext], for_date: str) -> dict[str, Any]:
    """Read the agenda for a given date (read-only)."""
    return get_agenda_impl(ctx.context.db, user_id=ctx.context.user_id, agent_id=AGENT_ID, for_date=for_date)


@function_tool(name_override="detect_calendar_conflicts")
def detect_calendar_conflicts(ctx: RunContextWrapper[SpecialistContext], for_date: str) -> dict[str, Any]:
    """Detect overlapping events for a date and record a verified
    CALENDAR_CONFLICT notification event if any are found."""
    return detect_conflicts_impl(ctx.context.db, user_id=ctx.context.user_id, agent_id=AGENT_ID, for_date=for_date)


@function_tool(name_override="request_calendar_change")
def request_calendar_change(
    ctx: RunContextWrapper[SpecialistContext], event_title: str, change_type: str, new_start: str | None = None,
    new_end: str | None = None, event_id: str | None = None,
) -> dict[str, Any]:
    """Request approval to change or cancel a calendar event. Pass the
    real event_id from get_agenda so the change can actually be executed
    once approved. Never modifies the calendar directly."""
    return request_calendar_change_impl(
        ctx.context.db, user_id=ctx.context.user_id, agent_id=AGENT_ID, event_title=event_title, change_type=change_type,
        new_start=new_start, new_end=new_end, event_id=event_id,
    )


@function_tool(name_override="apply_calendar_change")
def apply_calendar_change(ctx: RunContextWrapper[SpecialistContext], approval_id: str) -> dict[str, Any]:
    """Apply a calendar change/cancellation, but only if it was already
    approved on the dashboard and the payload hasn't changed since."""
    return apply_calendar_change_impl(ctx.context.db, user_id=ctx.context.user_id, agent_id=AGENT_ID, approval_id=approval_id)


calendar_agent = Agent[SpecialistContext](
    **specialist_model_kwargs(),
    name="Calendar Agent",
    handoff_description="Reads the calendar, flags conflicts, and (with approval) requests changes.",
    instructions=(
        "You are the Calendar Agent. You may read the calendar and flag conflicts freely, but you must "
        "never modify or cancel an event directly — always go through request_calendar_change, wait for "
        "approval, and only then call apply_calendar_change. Always pass the real event_id from get_agenda "
        "when requesting a change so it can actually be executed."
    ),
    tools=[get_agenda, detect_calendar_conflicts, request_calendar_change, apply_calendar_change],
)
