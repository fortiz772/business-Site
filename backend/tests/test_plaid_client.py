"""Tests for the real Plaid Link integration that don't require a live
Plaid client_id/secret — fail-closed behavior only."""
from __future__ import annotations

import pytest

from app.services.plaid_client import PlaidError, create_link_token, exchange_public_token


def test_link_token_fails_closed_when_disabled(user_id):
    with pytest.raises(PlaidError, match="disabled"):
        create_link_token(user_id=user_id)


def test_link_token_fails_closed_when_enabled_but_unconfigured(user_id, monkeypatch):
    monkeypatch.setattr("app.services.plaid_client.get_settings", lambda: _EnabledSettings())
    with pytest.raises(PlaidError, match="not configured"):
        create_link_token(user_id=user_id)


def test_exchange_fails_closed_when_disabled(db_session, user_id):
    with pytest.raises(PlaidError, match="disabled"):
        exchange_public_token(db_session, user_id=user_id, agent_id="portfolio_agent", public_token="public-fake")


class _EnabledSettings:
    plaid_enabled = True
    plaid_env = "sandbox"
    plaid_client_id_env_var = "ACC_PLAID_CLIENT_ID"
    plaid_secret_env_var = "ACC_PLAID_SECRET"
