"""Log/trace redaction. Applied to anything written to logs, traces, or
audit `detail` blobs so secrets never end up at rest in plaintext there
(Section 16: "Redact sensitive values from logs and tracing").
"""
from __future__ import annotations

import re
from typing import Any

_PATTERNS = [
    re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}"),  # email
    re.compile(r"\+?\d[\d\-\s]{7,}\d"),  # phone-like
    re.compile(r"(sk|pk|xox[abp]|ghp|glpat)-[A-Za-z0-9_\-]{10,}", re.IGNORECASE),  # API keys
    re.compile(r"Bearer\s+[A-Za-z0-9._\-]+", re.IGNORECASE),  # bearer tokens
]

_SENSITIVE_KEYS = {
    "password",
    "token",
    "access_token",
    "refresh_token",
    "api_key",
    "secret",
    "auth_token",
    "session_cookie",
    "account_number",
    "ssn",
}


def redact_text(text: str) -> str:
    redacted = text
    for pattern in _PATTERNS:
        redacted = pattern.sub("[REDACTED]", redacted)
    return redacted


def redact_mapping(data: Any) -> Any:
    if isinstance(data, dict):
        out = {}
        for k, v in data.items():
            if k.lower() in _SENSITIVE_KEYS:
                out[k] = "[REDACTED]"
            else:
                out[k] = redact_mapping(v)
        return out
    if isinstance(data, list):
        return [redact_mapping(v) for v in data]
    if isinstance(data, str):
        return redact_text(data)
    return data
