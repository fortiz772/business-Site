"""Real Google OAuth2 (Gmail + Calendar) authorization-code flow.

Uses the operator's own Google Cloud OAuth client — never bundled with
this repo, see README.md "Connecting Google". Read scopes are requested by
default; write scopes (gmail.send, calendar.events) require a separate,
explicit re-authorization, matching Section 13's "write access disabled
until explicitly granted."
"""
from __future__ import annotations

import os
from typing import Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models.connection import ServiceConnection
from app.security.signing import LinkVerificationError, sign_oauth_state, verify_oauth_state
from app.services import connection_credentials


class GoogleOAuthError(Exception):
    pass


_AGENT_PROVIDER = {"email_agent": "gmail", "calendar_agent": "calendar"}

_READ_SCOPES = {
    "gmail": [
        "https://www.googleapis.com/auth/gmail.readonly",
        "openid",
        "https://www.googleapis.com/auth/userinfo.email",
    ],
    "calendar": [
        "https://www.googleapis.com/auth/calendar.readonly",
        "openid",
        "https://www.googleapis.com/auth/userinfo.email",
    ],
}
_WRITE_SCOPES = {
    "gmail": ["https://www.googleapis.com/auth/gmail.send"],
    "calendar": ["https://www.googleapis.com/auth/calendar.events"],
}


def _client_config() -> dict:
    settings = get_settings()
    client_id = os.environ.get(settings.google_oauth_client_id_env_var)
    client_secret = os.environ.get(settings.google_oauth_client_secret_env_var)
    if not (client_id and client_secret):
        raise GoogleOAuthError(
            f"Google OAuth not configured: set {settings.google_oauth_client_id_env_var} and "
            f"{settings.google_oauth_client_secret_env_var} (see README.md 'Connecting Google')."
        )
    return {
        "web": {
            "client_id": client_id,
            "client_secret": client_secret,
            "auth_uri": "https://accounts.google.com/o/oauth2/auth",
            "token_uri": "https://oauth2.googleapis.com/token",
        }
    }


def _redirect_uri() -> str:
    return f"{get_settings().api_base_url}/connections/google/callback"


def build_authorization_url(*, user_id: str, agent_id: str, write: bool = False) -> str:
    if not get_settings().google_oauth_enabled:
        raise GoogleOAuthError("Google OAuth is disabled (set ACC_GOOGLE_OAUTH_ENABLED=true)")
    provider = _AGENT_PROVIDER.get(agent_id)
    if provider is None:
        raise GoogleOAuthError(f"agent {agent_id!r} has no Google provider")

    from google_auth_oauthlib.flow import Flow

    scopes = list(_READ_SCOPES[provider])
    if write:
        scopes += _WRITE_SCOPES[provider]

    flow = Flow.from_client_config(_client_config(), scopes=scopes)
    flow.redirect_uri = _redirect_uri()

    state = sign_oauth_state({"u": user_id, "a": agent_id, "p": provider, "w": write})
    url, _ = flow.authorization_url(
        access_type="offline",
        include_granted_scopes="true",
        prompt="consent",
        state=state,
    )
    return url


def handle_callback(db: Session, *, code: str, state: str) -> ServiceConnection:
    try:
        payload = verify_oauth_state(state)
    except LinkVerificationError as exc:
        raise GoogleOAuthError(str(exc)) from exc

    user_id, agent_id, provider, write = payload["u"], payload["a"], payload["p"], payload["w"]

    from google_auth_oauthlib.flow import Flow

    scopes = list(_READ_SCOPES[provider]) + (list(_WRITE_SCOPES[provider]) if write else [])
    flow = Flow.from_client_config(_client_config(), scopes=scopes)
    flow.redirect_uri = _redirect_uri()
    flow.fetch_token(code=code)
    creds = flow.credentials

    connection = db.execute(
        select(ServiceConnection).where(ServiceConnection.user_id == user_id, ServiceConnection.provider == provider)
    ).scalar_one_or_none()
    if connection is None:
        connection = ServiceConnection(user_id=user_id, owner_agent_id=agent_id, provider=provider)
        db.add(connection)

    connection.owner_agent_id = agent_id
    connection.read_scopes = _READ_SCOPES[provider]
    if write:
        connection.write_scopes = _WRITE_SCOPES[provider]
        connection.write_enabled = True

    connection_credentials.store_tokens(
        db,
        connection,
        access_token=creds.token,
        refresh_token=creds.refresh_token,
        token_expires_at=creds.expiry,
        external_account_label=_fetch_email(creds),
        provider_metadata={"granted_scopes": creds.scopes},
    )
    return connection


def _fetch_email(creds) -> Optional[str]:
    try:
        from googleapiclient.discovery import build

        service = build("oauth2", "v2", credentials=creds, cache_discovery=False)
        info = service.userinfo().get().execute()
        return info.get("email")
    except Exception:  # noqa: BLE001
        return None
