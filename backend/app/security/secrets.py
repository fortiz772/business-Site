"""Secret handling boundary.

Rule: no destination email/phone number, OAuth token, API key, or other
credential may ever be passed into an LLM prompt, logged, or written to
source control. Agents/tools only ever see opaque destination IDs and
display hints (e.g. "f***@g***.com"); the real value is decrypted here, at
the moment a provider actually sends, and nowhere else.
"""
from __future__ import annotations

import base64
import os

from cryptography.fernet import Fernet


def _fernet() -> Fernet:
    key = os.environ.get("ACC_ENCRYPTION_KEY")
    if not key:
        # Deterministic dev-only key so local/test runs work without setup.
        # Hosted deployments MUST set ACC_ENCRYPTION_KEY via the secret store.
        key = base64.urlsafe_b64encode(b"0" * 32).decode()
    return Fernet(key.encode() if isinstance(key, str) else key)


def encrypt_value(plaintext: str) -> str:
    return _fernet().encrypt(plaintext.encode()).decode()


def decrypt_value(ciphertext: str) -> str:
    return _fernet().decrypt(ciphertext.encode()).decode()


def display_hint_for_email(email: str) -> str:
    local, _, domain = email.partition("@")
    domain_label = domain.split(".")[0] if domain else ""
    return f"{local[:1]}***@{domain_label[:1]}***"


def display_hint_for_phone(phone: str) -> str:
    digits = "".join(c for c in phone if c.isdigit())
    return f"***-***-{digits[-4:]}" if len(digits) >= 4 else "***"
