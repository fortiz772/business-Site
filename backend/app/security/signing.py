"""Short-lived signed dashboard links.

A link identifies a pending item (task, approval, notification) but never
performs the action itself and never carries an approval decision — Section
7/16: "A notification link never directly performs the consequential
action" and "Require authenticated dashboard access."
"""
from __future__ import annotations

from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer

from app.config import get_settings


def _serializer() -> URLSafeTimedSerializer:
    settings = get_settings()
    return URLSafeTimedSerializer(settings.link_signing_secret, salt="acc-dashboard-link")


def sign_dashboard_reference(*, resource_type: str, resource_id: str, user_id: str) -> str:
    payload = {"t": resource_type, "id": resource_id, "u": user_id}
    return _serializer().dumps(payload)


def build_dashboard_link(*, resource_type: str, resource_id: str, user_id: str) -> str:
    settings = get_settings()
    token = sign_dashboard_reference(resource_type=resource_type, resource_id=resource_id, user_id=user_id)
    return f"{settings.dashboard_base_url}/r/{resource_type}/{resource_id}?token={token}"


class LinkVerificationError(Exception):
    pass


def verify_dashboard_reference(token: str, max_age_seconds: int | None = None) -> dict:
    settings = get_settings()
    try:
        return _serializer().loads(token, max_age=max_age_seconds or settings.link_default_ttl_seconds)
    except SignatureExpired as exc:
        raise LinkVerificationError("link_expired") from exc
    except BadSignature as exc:
        raise LinkVerificationError("link_invalid") from exc


def _oauth_state_serializer() -> URLSafeTimedSerializer:
    settings = get_settings()
    return URLSafeTimedSerializer(settings.link_signing_secret, salt="acc-oauth-state")


def sign_oauth_state(payload: dict) -> str:
    """Signs an OAuth `state` parameter so the callback can trust
    user_id/agent_id/etc. came from an authorize URL we issued, not from
    whatever a third party appends to the redirect (CSRF protection for
    the OAuth flow, separate from the dashboard-link signer above)."""
    return _oauth_state_serializer().dumps(payload)


def verify_oauth_state(token: str, max_age_seconds: int = 600) -> dict:
    try:
        return _oauth_state_serializer().loads(token, max_age=max_age_seconds)
    except SignatureExpired as exc:
        raise LinkVerificationError("oauth_state_expired") from exc
    except BadSignature as exc:
        raise LinkVerificationError("oauth_state_invalid") from exc
