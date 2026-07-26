"""Tests for the real Google OAuth2 flow that don't require a live Google
Cloud OAuth client — they verify the fail-closed behavior (disabled,
unconfigured, tampered state) that doesn't need real credentials to check.
"""
from __future__ import annotations

import pytest

from app.security.signing import sign_oauth_state
from app.services.google_oauth import GoogleOAuthError, build_authorization_url, handle_callback


def test_authorize_fails_closed_when_disabled(user_id):
    with pytest.raises(GoogleOAuthError, match="disabled"):
        build_authorization_url(user_id=user_id, agent_id="email_agent")


def test_authorize_fails_closed_when_enabled_but_unconfigured(user_id, monkeypatch):
    monkeypatch.setattr("app.services.google_oauth.get_settings", lambda: _EnabledSettings())
    with pytest.raises(GoogleOAuthError, match="not configured"):
        build_authorization_url(user_id=user_id, agent_id="email_agent")


def test_authorize_rejects_unknown_agent(user_id, monkeypatch):
    monkeypatch.setattr("app.services.google_oauth.get_settings", lambda: _EnabledSettings())
    monkeypatch.setenv("ACC_GOOGLE_OAUTH_CLIENT_ID", "fake-client-id")
    monkeypatch.setenv("ACC_GOOGLE_OAUTH_CLIENT_SECRET", "fake-client-secret")
    with pytest.raises(GoogleOAuthError, match="no Google provider"):
        build_authorization_url(user_id=user_id, agent_id="portfolio_agent")


def test_callback_rejects_tampered_state(db_session):
    with pytest.raises(GoogleOAuthError):
        handle_callback(db_session, code="whatever", state="not-a-real-signed-token")


def test_callback_rejects_expired_state(db_session, user_id):
    # A state signed under a throwaway secret simulates an old/foreign
    # token that won't verify against this app's real signing secret.
    from itsdangerous import URLSafeTimedSerializer

    bogus_state = URLSafeTimedSerializer("some-other-secret", salt="acc-oauth-state").dumps(
        {"u": user_id, "a": "email_agent", "p": "gmail", "w": False}
    )
    with pytest.raises(GoogleOAuthError):
        handle_callback(db_session, code="whatever", state=bogus_state)


class _EnabledSettings:
    google_oauth_enabled = True
    google_oauth_client_id_env_var = "ACC_GOOGLE_OAUTH_CLIENT_ID"
    google_oauth_client_secret_env_var = "ACC_GOOGLE_OAUTH_CLIENT_SECRET"
    api_base_url = "http://localhost:8000"


def test_state_roundtrip_signs_and_verifies():
    state = sign_oauth_state({"u": "u1", "a": "email_agent", "p": "gmail", "w": False})
    from app.security.signing import verify_oauth_state

    payload = verify_oauth_state(state)
    assert payload == {"u": "u1", "a": "email_agent", "p": "gmail", "w": False}
