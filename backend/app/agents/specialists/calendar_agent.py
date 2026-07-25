"""Calendar Agent.

Reads the calendar freely (read connection); any change, and in particular
any cancellation, requires an approval showing the exact before/after
verbatim — the Chief of Staff itself is barred from touching calendar
events at all (Section 1), and even this specialist never writes without
`is_executable` confirming a still-valid approval.
"""
from __future__ import annotations

from typing import Any

from agents import Agent, RunContextWrapper, function_tool
from sqlalchemy.orm import Session

from app.agents.context import SpecialistContext
from app.agents.permissions import require_connection
from app.models.enums import AgentId, Severity
from app.services import approval_service, notification_service

AGENT_ID = AgentId.CALENDAR.value


def get_agenda_impl(db: Session, *, user_id: str, agent_id: str, for_date: str) -> dict[str, Any]:
    require_connection(db, user_id=user_id, agent_id=agent_id, provider="calendar")
    # MOCK DATA — Phase 1 has no live calendar integration; see README.md.
    return {
        "date": for_date,
        "events": [
            {"title": "Investor sync", "start": f"{for_date}T10:00:00", "end": f"{for_date}T10:30:00"},
            {"title": "Client Portal review", "start": f"{for_date}T10:15:00", "end": f"{for_date}T11:00:00"},
        ],
        "source": "mock_calendar_provider",
    }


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
    db: Session, *, user_id: str, agent_id: str, event_title: str, change_type: str, new_start: str | None, new_end: str | None
) -> dict[str, Any]:
    require_connection(db, user_id=user_id, agent_id=agent_id, provider="calendar")
    payload = {"event_title": event_title, "change_type": change_type, "new_start": new_start, "new_end": new_end}
    action_type = "calendar_cancellation" if change_type == "cancel" else "calendar_change"
    approval, link = approval_service.create_approval(db, user_id=user_id, agent_id=agent_id, action_type=action_type, payload=payload)
    return {"status": "WAITING_FOR_APPROVAL", "approval_id": approval.id, "dashboard_url": link, "payload": payload}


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
    new_end: str | None = None,
) -> dict[str, Any]:
    """Request approval to change or cancel a calendar event. Never
    modifies the calendar directly."""
    return request_calendar_change_impl(
        ctx.context.db, user_id=ctx.context.user_id, agent_id=AGENT_ID, event_title=event_title, change_type=change_type,
        new_start=new_start, new_end=new_end,
    )


calendar_agent = Agent[SpecialistContext](
    name="Calendar Agent",
    handoff_description="Reads the calendar, flags conflicts, and (with approval) requests changes.",
    instructions=(
        "You are the Calendar Agent. You may read the calendar and flag conflicts freely, but you must "
        "never modify or cancel an event directly — always go through request_calendar_change and wait "
        "for approval."
    ),
    tools=[get_agenda, detect_calendar_conflicts, request_calendar_change],
)
