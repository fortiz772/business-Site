"""Generic OAuth2 authorization-code flow for providers without an
official Python SDK bundled elsewhere (LinkedIn, Freelancer.com). Google
and Plaid have their own dedicated modules because they have official
client libraries; this one just does plain OAuth2 over HTTP with httpx.

Uses the operator's own developer app credentials for each provider —
never bundled with this repo, see README.md "Connecting LinkedIn" /
"Connecting Freelancer".
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Optional

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models.connection import ServiceConnection
from app.security.signing import LinkVerificationError, sign_oauth_state, verify_oauth_state
from app.services import connection_credentials


class OAuth2Error(Exception):
    pass


@dataclass(frozen=True)
class ProviderOAuthConfig:
    provider: str
    authorize_url: str
    token_url: str
    read_scopes: list[str]
    write_scopes: list[str]
    enabled_attr: str
    client_id_env_var_attr: str
    client_secret_env_var_attr: str
    # Some providers (LinkedIn) want scopes space-separated, others (Freelancer) comma-separated.
    scope_separator: str = " "


PROVIDERS: dict[str, ProviderOAuthConfig] = {
    "linkedin": ProviderOAuthConfig(
        provider="linkedin",
        authorize_url="https://www.linkedin.com/oauth/v2/authorization",
        token_url="https://www.linkedin.com/oauth/v2/accessToken",
        read_scopes=["openid", "profile", "email"],
        write_scopes=["w_member_social"],
        enabled_attr="linkedin_oauth_enabled",
        client_id_env_var_attr="linkedin_client_id_env_var",
        client_secret_env_var_attr="linkedin_client_secret_env_var",
        scope_separator=" ",
    ),
    "freelancer": ProviderOAuthConfig(
        provider="freelancer",
        authorize_url="https://accounts.freelancer.com/oauth/authorize",
        token_url="https://accounts.freelancer.com/oauth/token",
        read_scopes=["basic"],
        write_scopes=["post_project"],
        enabled_attr="freelancer_oauth_enabled",
        client_id_env_var_attr="freelancer_client_id_env_var",
        client_secret_env_var_attr="freelancer_client_secret_env_var",
        scope_separator=",",
    ),
}


def _config(provider: str) -> ProviderOAuthConfig:
    cfg = PROVIDERS.get(provider)
    if cfg is None:
        raise OAuth2Error(f"unknown OAuth2 provider {provider!r}")
    return cfg


def _redirect_uri(provider: str) -> str:
    return f"{get_settings().api_base_url}/connections/{provider}/callback"


def _credentials(cfg: ProviderOAuthConfig) -> tuple[str, str]:
    settings = get_settings()
    if not getattr(settings, cfg.enabled_attr):
        raise OAuth2Error(f"{cfg.provider} OAuth is disabled (set ACC_{cfg.provider.upper()}_OAUTH_ENABLED=true)")

    client_id_env_var = getattr(settings, cfg.client_id_env_var_attr)
    client_secret_env_var = getattr(settings, cfg.client_secret_env_var_attr)
    client_id = os.environ.get(client_id_env_var)
    client_secret = os.environ.get(client_secret_env_var)
    if not (client_id and client_secret):
        raise OAuth2Error(
            f"{cfg.provider} not configured: set {client_id_env_var} and {client_secret_env_var} "
            f"(see README.md 'Connecting {cfg.provider.capitalize()}')."
        )
    return client_id, client_secret


def build_authorization_url(*, provider: str, user_id: str, agent_id: str, write: bool = False) -> str:
    cfg = _config(provider)
    client_id, _ = _credentials(cfg)

    scopes = list(cfg.read_scopes) + (list(cfg.write_scopes) if write else [])
    state = sign_oauth_state({"u": user_id, "a": agent_id, "p": provider, "w": write})

    params = {
        "response_type": "code",
        "client_id": client_id,
        "redirect_uri": _redirect_uri(provider),
        "scope": cfg.scope_separator.join(scopes),
        "state": state,
    }
    query = httpx.QueryParams(params)
    return f"{cfg.authorize_url}?{query}"


def handle_callback(db: Session, *, provider: str, code: str, state: str) -> ServiceConnection:
    cfg = _config(provider)
    client_id, client_secret = _credentials(cfg)

    try:
        payload = verify_oauth_state(state)
    except LinkVerificationError as exc:
        raise OAuth2Error(str(exc)) from exc

    user_id, agent_id, write = payload["u"], payload["a"], payload["w"]

    response = httpx.post(
        cfg.token_url,
        data={
            "grant_type": "authorization_code",
            "code": code,
            "redirect_uri": _redirect_uri(provider),
            "client_id": client_id,
            "client_secret": client_secret,
        },
        headers={"Accept": "application/json"},
        timeout=15.0,
    )
    if response.status_code >= 400:
        raise OAuth2Error(f"{provider} rejected the token exchange: {response.status_code} {response.text[:300]}")

    token_data = response.json()
    access_token = token_data.get("access_token")
    if not access_token:
        raise OAuth2Error(f"{provider} token response had no access_token")

    expires_in = token_data.get("expires_in")
    token_expires_at = datetime.utcnow() + timedelta(seconds=int(expires_in)) if expires_in else None

    connection = db.execute(
        select(ServiceConnection).where(ServiceConnection.user_id == user_id, ServiceConnection.provider == provider)
    ).scalar_one_or_none()
    if connection is None:
        connection = ServiceConnection(user_id=user_id, owner_agent_id=agent_id, provider=provider)
        db.add(connection)

    connection.owner_agent_id = agent_id
    connection.read_scopes = cfg.read_scopes
    if write:
        connection.write_scopes = cfg.write_scopes
        connection.write_enabled = True

    connection_credentials.store_tokens(
        db,
        connection,
        access_token=access_token,
        refresh_token=token_data.get("refresh_token"),
        token_expires_at=token_expires_at,
        provider_metadata={"token_type": token_data.get("token_type")},
    )
    return connection
