"""Responsive HTML + plain-text email rendering (Section 6).

Templates only ever receive the already-redacted `evidence_summary` dict
and short/detailed summaries produced by NotificationService — never raw
tool output, logs, or credentials. Callers are responsible for keeping
those fields free of the forbidden content listed in Section 6; this module
just lays them out.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Optional


@dataclass
class EmailContent:
    subject: str
    text: str
    html: str


def _section(title: str, lines: list[str]) -> str:
    if not lines:
        return ""
    items = "".join(f"<li>{line}</li>" for line in lines)
    return f'<h3 style="margin:20px 0 6px;font-size:14px;color:#334155;">{title}</h3><ul style="margin:0;padding-left:18px;color:#475569;font-size:14px;line-height:1.6;">{items}</ul>'


def _section_text(title: str, lines: list[str]) -> str:
    if not lines:
        return ""
    body = "\n".join(f"  - {line}" for line in lines)
    return f"{title}\n{body}\n"


def render_project_completion_email(
    *,
    project_name: str,
    outcome: str,
    requested: str,
    completed: list[str],
    evidence: list[str],
    tests: list[str],
    files_changed: list[str],
    external_actions: list[str],
    actions_not_performed: list[str],
    pending_approvals: list[str],
    problems: list[str],
    remaining_work: list[str],
    cost_summary: Optional[str],
    dashboard_url: str,
    is_test: bool = False,
) -> EmailContent:
    subject = f"[Agent Report] {project_name} — Completed"
    if is_test:
        subject = f"[TEST] {subject}"

    sections_html = "".join(
        [
            f'<p style="font-size:15px;color:#0f172a;"><strong>Outcome:</strong> {outcome}</p>',
            _section("What was requested", [requested]),
            _section("What was completed", completed),
            _section("Evidence", evidence),
            _section("Tests and validation", tests),
            _section("Files, repositories, or records changed", files_changed),
            _section("External actions performed", external_actions),
            _section("Actions not performed", actions_not_performed),
            _section("Pending approvals", pending_approvals),
            _section("Problems encountered", problems),
            _section("Remaining work", remaining_work),
            _section("Cost / usage summary", [cost_summary] if cost_summary else []),
        ]
    )

    test_banner_html = (
        '<div style="background:#fef9c3;color:#854d0e;padding:8px 12px;border-radius:6px;'
        'font-size:12px;font-weight:600;margin-bottom:16px;">TEST NOTIFICATION — no real action occurred</div>'
        if is_test
        else ""
    )

    html = f"""
<div style="font-family:-apple-system,Segoe UI,Roboto,sans-serif;max-width:640px;margin:0 auto;padding:24px;">
  {test_banner_html}
  <h2 style="font-size:18px;color:#0f172a;margin-bottom:4px;">{project_name}</h2>
  {sections_html}
  <p style="margin-top:24px;">
    <a href="{dashboard_url}" style="background:#2563eb;color:#fff;padding:10px 18px;border-radius:8px;
       text-decoration:none;font-size:14px;">View secure dashboard</a>
  </p>
  <p style="font-size:11px;color:#94a3b8;margin-top:24px;">
    This link requires you to sign in and does not itself approve or perform any action.
  </p>
</div>
""".strip()

    text_sections = "".join(
        [
            f"Outcome: {outcome}\n\n",
            f"What was requested:\n  {requested}\n\n",
            _section_text("What was completed:", completed),
            _section_text("Evidence:", evidence),
            _section_text("Tests and validation:", tests),
            _section_text("Files, repositories, or records changed:", files_changed),
            _section_text("External actions performed:", external_actions),
            _section_text("Actions not performed:", actions_not_performed),
            _section_text("Pending approvals:", pending_approvals),
            _section_text("Problems encountered:", problems),
            _section_text("Remaining work:", remaining_work),
        ]
    )
    text = (
        ("TEST NOTIFICATION — no real action occurred\n\n" if is_test else "")
        + f"{project_name}\n\n{text_sections}\nSecure dashboard: {dashboard_url}\n"
        "(sign-in required; this link does not itself approve or perform any action)\n"
    )

    return EmailContent(subject=subject, text=text, html=html)


def render_daily_digest_email(
    *,
    brief_label: str,
    needs_attention: list[str],
    completed: list[str],
    in_progress: list[str],
    blocked_or_failed: list[str],
    upcoming_calendar: list[str],
    portfolio_alerts: list[str],
    business_opportunities: list[str],
    suggested_next_actions: list[str],
    dashboard_url: str,
    is_test: bool = False,
) -> EmailContent:
    subject = f"[Agent Report] {brief_label}"
    if is_test:
        subject = f"[TEST] {subject}"

    groups = [
        ("Needs attention", needs_attention),
        ("Completed", completed),
        ("In progress", in_progress),
        ("Blocked or failed", blocked_or_failed),
        ("Upcoming calendar", upcoming_calendar),
        ("Portfolio alerts", portfolio_alerts),
        ("Business opportunities", business_opportunities),
        ("Suggested next actions", suggested_next_actions),
    ]

    html_body = "".join(_section(title, items) for title, items in groups)
    html = f"""
<div style="font-family:-apple-system,Segoe UI,Roboto,sans-serif;max-width:640px;margin:0 auto;padding:24px;">
  <h2 style="font-size:18px;color:#0f172a;">{brief_label}</h2>
  {html_body}
  <p style="margin-top:24px;">
    <a href="{dashboard_url}" style="background:#2563eb;color:#fff;padding:10px 18px;border-radius:8px;
       text-decoration:none;font-size:14px;">Open dashboard</a>
  </p>
</div>
""".strip()

    text = f"{brief_label}\n\n" + "".join(_section_text(title, items) for title, items in groups)
    text += f"\nDashboard: {dashboard_url}\n"

    return EmailContent(subject=subject, text=text, html=html)


def render_generic_event_email(
    *, title: str, detailed_summary: str, dashboard_url: str, is_test: bool = False
) -> EmailContent:
    subject = f"[Agent Report] {title}"
    if is_test:
        subject = f"[TEST] {subject}"
    html = f"""
<div style="font-family:-apple-system,Segoe UI,Roboto,sans-serif;max-width:640px;margin:0 auto;padding:24px;">
  <h2 style="font-size:18px;color:#0f172a;">{title}</h2>
  <p style="font-size:14px;color:#334155;line-height:1.6;">{detailed_summary}</p>
  <p style="margin-top:24px;">
    <a href="{dashboard_url}" style="background:#2563eb;color:#fff;padding:10px 18px;border-radius:8px;
       text-decoration:none;font-size:14px;">View secure dashboard</a>
  </p>
</div>
""".strip()
    text = f"{title}\n\n{detailed_summary}\n\nDashboard: {dashboard_url}\n"
    return EmailContent(subject=subject, text=text, html=html)
