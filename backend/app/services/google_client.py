"""Builds a refreshable google.oauth2.credentials.Credentials from a
ServiceConnection's encrypted tokens, refreshing (and persisting the new
access token) when needed. Shared by the Email and Calendar agents.
"""
from __future__ import annotations

import os

from sqlalchemy.orm import Session

from app.config import get_settings
from app.models.connection import ServiceConnection
from app.services import connection_credentials


def get_credentials(db: Session, connection: ServiceConnection):
    from google.auth.transport.requests import Request as GoogleAuthRequest
    from google.oauth2.credentials import Credentials

    settings = get_settings()
    client_id = os.environ.get(settings.google_oauth_client_id_env_var)
    client_secret = os.environ.get(settings.google_oauth_client_secret_env_var)

    creds = Credentials(
        token=connection_credentials.get_access_token(connection),
        refresh_token=connection_credentials.get_refresh_token(connection),
        token_uri="https://oauth2.googleapis.com/token",
        client_id=client_id,
        client_secret=client_secret,
        scopes=(connection.read_scopes or []) + (connection.write_scopes or []),
    )

    if connection_credentials.is_token_expired(connection) and creds.refresh_token:
        creds.refresh(GoogleAuthRequest())
        connection_credentials.store_tokens(
            db,
            connection,
            access_token=creds.token,
            refresh_token=creds.refresh_token or connection_credentials.get_refresh_token(connection),
            token_expires_at=creds.expiry,
        )

    return creds
