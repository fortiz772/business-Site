"""Concise, truthful SMS bodies (Section 7). No secrets, no full bodies,
no source code — just enough to identify what happened and a link to the
authenticated dashboard for details.
"""
from __future__ import annotations

_MAX_SMS_LENGTH = 320


def render_sms(*, headline: str, detail_lines: list[str], dashboard_url: str, is_test: bool = False) -> str:
    prefix = "[TEST] " if is_test else ""
    body_lines = [f"{prefix}{headline}"] + detail_lines + [f"Review: {dashboard_url}"]
    text = "\n".join(body_lines)
    if len(text) > _MAX_SMS_LENGTH:
        text = text[: _MAX_SMS_LENGTH - 1] + "…"
    return text
