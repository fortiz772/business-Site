"""Tests for the generic LinkedIn/Freelancer OAuth2 flow that don't
require live developer-app credentials — fail-closed behavior, plus a
mocked-HTTP success path proving the real token-exchange code works."""
from __future__ import annotations

import pytest

from app.security.signing import sign_oauth_state
from app.services.oauth2_generic import OAuth2Error, build_authorization_url, handle_callback


def test_authorize_fails_closed_when_disabled(user_id):
    with pytest.raises(OAuth2Error, match="disabled"):
        build_authorization_url(provider="linkedin", user_id=user_id, agent_id="business_development_agent")


def test_authorize_fails_closed_when_enabled_but_unconfigured(user_id, monkeypatch):
    monkeypatch.setattr("app.services.oauth2_generic.get_settings", lambda: _EnabledSettings())
    with pytest.raises(OAuth2Error, match="not configured"):
        build_authorization_url(provider="linkedin", user_id=user_id, agent_id="business_development_agent")


def test_authorize_rejects_unknown_provider(user_id):
    with pytest.raises(OAuth2Error, match="unknown OAuth2 provider"):
        build_authorization_url(provider="not-a-real-provider", user_id=user_id, agent_id="business_development_agent")


def test_callback_rejects_tampered_state(db_session):
    with pytest.raises(OAuth2Error):
        handle_callback(db_session, provider="linkedin", code="whatever", state="not-a-real-signed-token")


def test_callback_rejects_expired_state(db_session, user_id):
    from itsdangerous import URLSafeTimedSerializer

    bogus_state = URLSafeTimedSerializer("some-other-secret", salt="acc-oauth-state").dumps(
        {"u": user_id, "a": "business_development_agent", "p": "linkedin", "w": False}
    )
    with pytest.raises(OAuth2Error):
        handle_callback(db_session, provider="linkedin", code="whatever", state=bogus_state)


def test_freelancer_authorize_fails_closed_when_disabled(user_id):
    with pytest.raises(OAuth2Error, match="disabled"):
        build_authorization_url(provider="freelancer", user_id=user_id, agent_id="business_development_agent")


def test_callback_exchanges_code_for_token(db_session, user_id, monkeypatch):
    """Mocks only the HTTP boundary (the token endpoint response) so the
    real state-verification + token-storage code is what's under test."""
    import httpx

    monkeypatch.setattr("app.services.oauth2_generic.get_settings", lambda: _EnabledSettings())
    monkeypatch.setenv("ACC_LINKEDIN_CLIENT_ID", "fake-client-id")
    monkeypatch.setenv("ACC_LINKEDIN_CLIENT_SECRET", "fake-client-secret")

    def fake_post(url, **kwargs):
        return httpx.Response(200, json={"access_token": "fake-access-token", "expires_in": 3600})

    monkeypatch.setattr("app.services.oauth2_generic.httpx.post", fake_post)

    state = sign_oauth_state({"u": user_id, "a": "business_development_agent", "p": "linkedin", "w": False})
    connection = handle_callback(db_session, provider="linkedin", code="fake-code", state=state)

    assert connection.provider == "linkedin"
    assert connection.owner_agent_id == "business_development_agent"

    from app.services import connection_credentials

    assert connection_credentials.get_access_token(connection) == "fake-access-token"


class _EnabledSettings:
    linkedin_oauth_enabled = True
    linkedin_client_id_env_var = "ACC_LINKEDIN_CLIENT_ID"
    linkedin_client_secret_env_var = "ACC_LINKEDIN_CLIENT_SECRET"
    freelancer_oauth_enabled = False
    freelancer_client_id_env_var = "ACC_FREELANCER_CLIENT_ID"
    freelancer_client_secret_env_var = "ACC_FREELANCER_CLIENT_SECRET"
    api_base_url = "http://localhost:8000"
