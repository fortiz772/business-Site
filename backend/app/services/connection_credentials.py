"""Encrypted storage/retrieval for real provider credentials on a
ServiceConnection. This is the only place tokens are decrypted — callers
get a plaintext token back to hand directly to a provider SDK call, never
to log, never to hand to an LLM (Section 16: "Do not expose secrets to
the language model").
"""
from __future__ import annotations

from datetime import datetime
from typing import Any, Optional

from sqlalchemy.orm import Session

from app.models.connection import ServiceConnection
from app.models.enums import ConnectionStatus
from app.security.secrets import decrypt_value, encrypt_value


def store_tokens(
    db: Session,
    connection: ServiceConnection,
    *,
    access_token: str,
    refresh_token: Optional[str] = None,
    token_expires_at: Optional[datetime] = None,
    external_account_label: Optional[str] = None,
    provider_metadata: Optional[dict[str, Any]] = None,
) -> ServiceConnection:
    connection.encrypted_access_token = encrypt_value(access_token)
    if refresh_token:
        connection.encrypted_refresh_token = encrypt_value(refresh_token)
    connection.token_expires_at = token_expires_at
    if external_account_label:
        connection.external_account_label = external_account_label
    if provider_metadata is not None:
        connection.provider_metadata = provider_metadata
    connection.status = ConnectionStatus.CONNECTED.value
    db.flush()
    return connection


def get_access_token(connection: ServiceConnection) -> str:
    if not connection.encrypted_access_token:
        raise ValueError(f"connection {connection.id} ({connection.provider}) has no stored access token")
    return decrypt_value(connection.encrypted_access_token)


def get_refresh_token(connection: ServiceConnection) -> Optional[str]:
    if not connection.encrypted_refresh_token:
        return None
    return decrypt_value(connection.encrypted_refresh_token)


def is_token_expired(connection: ServiceConnection, *, skew_seconds: int = 60) -> bool:
    if connection.token_expires_at is None:
        return False
    from datetime import timedelta

    return datetime.utcnow() >= connection.token_expires_at - timedelta(seconds=skew_seconds)
