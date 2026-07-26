"""Least-privilege connection management (Section 13).

`POST /connect` remains a manual stub for providers without a wired OAuth
flow (Fiverr has no public third-party API at all); Google (Gmail/
Calendar), Plaid (Portfolio), LinkedIn, and Freelancer.com (Business
Development) below are real — see README.md "Connecting Google" /
"Connecting Plaid" / "Connecting LinkedIn" / "Connecting Freelancer". The
data model and defaults are real throughout: read access on, write access
off, no standing authority beyond `standing_authority_expires_at` unless
the user explicitly extends it.
"""
from __future__ import annotations

from datetime import datetime, timedelta
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import RedirectResponse
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user_id, get_db
from app.config import get_settings
from app.models.connection import ServiceConnection
from app.models.enums import ConnectionStatus

router = APIRouter(prefix="/connections", tags=["connections"])


def _serialize(c: ServiceConnection) -> dict:
    return {
        "id": c.id,
        "provider": c.provider,
        "owner_agent_id": c.owner_agent_id,
        "status": c.status,
        "read_scopes": c.read_scopes,
        "write_scopes": c.write_scopes,
        "write_enabled": c.write_enabled,
        "always_allow": c.always_allow,
        "external_account_label": c.external_account_label,
        "is_real_connection": bool(c.encrypted_access_token),
        "last_used_at": c.last_used_at.isoformat() if c.last_used_at else None,
        "last_successful_sync_at": c.last_successful_sync_at.isoformat() if c.last_successful_sync_at else None,
        "token_expires_at": c.token_expires_at.isoformat() if c.token_expires_at else None,
        "standing_authority_expires_at": c.standing_authority_expires_at.isoformat() if c.standing_authority_expires_at else None,
    }


@router.get("")
def list_connections(db: Session = Depends(get_db), user_id: str = Depends(get_current_user_id)):
    rows = db.execute(select(ServiceConnection).where(ServiceConnection.user_id == user_id)).scalars().all()
    return [_serialize(c) for c in rows]


class ConnectIn(BaseModel):
    provider: str
    owner_agent_id: str
    read_scopes: list[str] = []
    always_allow: bool = False
    standing_authority_days: int = 30


@router.post("/connect")
def connect(body: ConnectIn, db: Session = Depends(get_db), user_id: str = Depends(get_current_user_id)):
    existing = db.execute(
        select(ServiceConnection).where(ServiceConnection.user_id == user_id, ServiceConnection.provider == body.provider)
    ).scalar_one_or_none()
    conn = existing or ServiceConnection(user_id=user_id, provider=body.provider, owner_agent_id=body.owner_agent_id)
    conn.owner_agent_id = body.owner_agent_id
    conn.status = ConnectionStatus.CONNECTED.value
    conn.read_scopes = body.read_scopes
    conn.write_enabled = False  # Section 13: write access disabled until explicitly granted
    conn.always_allow = body.always_allow
    conn.standing_authority_expires_at = (
        datetime.utcnow() + timedelta(days=body.standing_authority_days) if body.always_allow else None
    )
    db.add(conn)
    db.flush()
    return _serialize(conn)


def _get_or_404(db: Session, user_id: str, connection_id: str) -> ServiceConnection:
    conn = db.execute(
        select(ServiceConnection).where(ServiceConnection.id == connection_id, ServiceConnection.user_id == user_id)
    ).scalar_one_or_none()
    if conn is None:
        raise HTTPException(404, "connection_not_found")
    return conn


class EnableWriteIn(BaseModel):
    write_scopes: list[str] = []


@router.post("/{connection_id}/enable-write")
def enable_write(connection_id: str, body: EnableWriteIn, db: Session = Depends(get_db), user_id: str = Depends(get_current_user_id)):
    conn = _get_or_404(db, user_id, connection_id)
    conn.write_enabled = True
    conn.write_scopes = body.write_scopes
    db.flush()
    return _serialize(conn)


@router.post("/{connection_id}/pause")
def pause(connection_id: str, db: Session = Depends(get_db), user_id: str = Depends(get_current_user_id)):
    conn = _get_or_404(db, user_id, connection_id)
    conn.status = ConnectionStatus.PAUSED.value
    conn.paused_at = datetime.utcnow()
    db.flush()
    return _serialize(conn)


@router.post("/{connection_id}/reauthorize")
def reauthorize(connection_id: str, db: Session = Depends(get_db), user_id: str = Depends(get_current_user_id)):
    conn = _get_or_404(db, user_id, connection_id)
    conn.status = ConnectionStatus.CONNECTED.value
    conn.paused_at = None
    conn.token_expires_at = datetime.utcnow() + timedelta(days=90)
    db.flush()
    return _serialize(conn)


@router.post("/{connection_id}/revoke")
def revoke(connection_id: str, db: Session = Depends(get_db), user_id: str = Depends(get_current_user_id)):
    conn = _get_or_404(db, user_id, connection_id)
    conn.status = ConnectionStatus.REVOKED.value
    conn.write_enabled = False
    conn.revoked_at = datetime.utcnow()
    # Discard stored credentials outright, not just flip a flag — a
    # revoked connection should leave nothing usable behind.
    conn.encrypted_access_token = None
    conn.encrypted_refresh_token = None
    db.flush()
    return _serialize(conn)


# ---- Real Google OAuth2 (Gmail + Calendar) -----------------------------------------------------


@router.get("/google/authorize")
def google_authorize(
    agent_id: str, write: bool = False, db: Session = Depends(get_db), user_id: str = Depends(get_current_user_id)
):
    """Redirects to Google's real consent screen. `agent_id` must be
    `email_agent` (Gmail) or `calendar_agent` (Calendar); `write=true`
    requests the send/events scope on top of the default read-only scope
    (Section 13: write is opt-in, separate from the initial connect).

    If Google OAuth isn't enabled/configured yet, this bounces back to the
    dashboard with `?error=` instead of stranding the browser on a raw
    JSON error page — the user clicked a link inside the app and should
    land back inside the app, not on the API host."""
    from app.services.google_oauth import GoogleOAuthError, build_authorization_url

    try:
        url = build_authorization_url(user_id=user_id, agent_id=agent_id, write=write)
    except GoogleOAuthError as exc:
        return RedirectResponse(f"{get_settings().dashboard_base_url}/connections?error={exc}")
    return RedirectResponse(url)


@router.get("/google/callback")
def google_callback(code: str, state: str, db: Session = Depends(get_db)):
    """Google redirects here after consent. user_id/agent_id come from the
    signed `state` (see google_oauth.build_authorization_url), not from
    anything the browser/query string could forge."""
    from app.services.google_oauth import GoogleOAuthError, handle_callback

    settings = get_settings()
    try:
        connection = handle_callback(db, code=code, state=state)
    except GoogleOAuthError as exc:
        return RedirectResponse(f"{settings.dashboard_base_url}/connections?error={exc}")
    return RedirectResponse(f"{settings.dashboard_base_url}/connections?connected={connection.provider}")


# ---- Real Plaid Link (Portfolio Agent) -----------------------------------------------------


@router.post("/plaid/link-token")
def plaid_link_token(user_id: str = Depends(get_current_user_id)):
    """Creates a Plaid Link token for the frontend's Plaid Link widget to
    open. Uses your own Plaid client_id/secret — see README.md 'Connecting
    Plaid'. Free in Plaid's Sandbox environment, no real bank needed."""
    from app.services.plaid_client import PlaidError, create_link_token

    try:
        link_token = create_link_token(user_id=user_id)
    except PlaidError as exc:
        raise HTTPException(400, str(exc)) from exc
    return {"link_token": link_token}


class PlaidExchangeIn(BaseModel):
    public_token: str


@router.post("/plaid/exchange")
def plaid_exchange(
    body: PlaidExchangeIn, db: Session = Depends(get_db), user_id: str = Depends(get_current_user_id)
):
    """Exchanges Plaid Link's public_token (returned to the frontend once
    the user finishes connecting their institution) for a real access
    token, stored encrypted."""
    from app.services.plaid_client import PlaidError, exchange_public_token

    try:
        connection = exchange_public_token(
            db, user_id=user_id, agent_id="portfolio_agent", public_token=body.public_token
        )
    except PlaidError as exc:
        raise HTTPException(400, str(exc)) from exc
    return _serialize(connection)


# ---- Real Twilio credential verification -----------------------------------------------------


@router.post("/twilio/verify")
def twilio_verify():
    """Actually calls Twilio's API to confirm ACC_TWILIO_ACCOUNT_SID/
    ACC_TWILIO_AUTH_TOKEN/ACC_TWILIO_FROM_NUMBER are real and that the
    from-number belongs to the account — not just that the env vars are
    present. On-demand only (not part of the /ready poll loop, to avoid
    hitting Twilio's API on every health check)."""
    from app.services.twilio_verification import TwilioVerificationError, verify_credentials

    try:
        report = verify_credentials()
    except TwilioVerificationError as exc:
        raise HTTPException(400, str(exc)) from exc
    return {"verified": True, **report}


# ---- Real LinkedIn / Freelancer OAuth2 (Business Development Agent) -----------------------------


@router.get("/linkedin/authorize")
def linkedin_authorize(write: bool = False, user_id: str = Depends(get_current_user_id)):
    """Redirects to LinkedIn's real consent screen. Read scopes only grant
    identity (openid/profile/email); `write=true` adds w_member_social so
    the agent can post an approved update on the member's behalf. Bounces
    back to the dashboard with `?error=` if not enabled/configured yet,
    same as the callback below, instead of stranding the browser on a raw
    JSON error page."""
    from app.services.oauth2_generic import OAuth2Error, build_authorization_url

    try:
        url = build_authorization_url(provider="linkedin", user_id=user_id, agent_id="business_development_agent", write=write)
    except OAuth2Error as exc:
        return RedirectResponse(f"{get_settings().dashboard_base_url}/connections?error={exc}")
    return RedirectResponse(url)


@router.get("/linkedin/callback")
def linkedin_callback(code: str, state: str, db: Session = Depends(get_db)):
    from app.services.oauth2_generic import OAuth2Error, handle_callback

    settings = get_settings()
    try:
        connection = handle_callback(db, provider="linkedin", code=code, state=state)
    except OAuth2Error as exc:
        return RedirectResponse(f"{settings.dashboard_base_url}/connections?error={exc}")
    return RedirectResponse(f"{settings.dashboard_base_url}/connections?connected={connection.provider}")


@router.get("/freelancer/authorize")
def freelancer_authorize(write: bool = False, user_id: str = Depends(get_current_user_id)):
    """Redirects to Freelancer.com's real consent screen. Read scope lets
    the agent browse active projects (leads); `write=true` adds the
    post_project scope needed to place a bid. Bounces back to the
    dashboard with `?error=` if not enabled/configured yet, same as the
    callback below, instead of stranding the browser on a raw JSON error
    page."""
    from app.services.oauth2_generic import OAuth2Error, build_authorization_url

    try:
        url = build_authorization_url(provider="freelancer", user_id=user_id, agent_id="business_development_agent", write=write)
    except OAuth2Error as exc:
        return RedirectResponse(f"{get_settings().dashboard_base_url}/connections?error={exc}")
    return RedirectResponse(url)


@router.get("/freelancer/callback")
def freelancer_callback(code: str, state: str, db: Session = Depends(get_db)):
    from app.services.oauth2_generic import OAuth2Error, handle_callback

    settings = get_settings()
    try:
        connection = handle_callback(db, provider="freelancer", code=code, state=state)
    except OAuth2Error as exc:
        return RedirectResponse(f"{settings.dashboard_base_url}/connections?error={exc}")
    return RedirectResponse(f"{settings.dashboard_base_url}/connections?connected={connection.provider}")
