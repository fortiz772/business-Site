"""Tests for real Twilio credential verification that don't require a
live Twilio account or network access — fail-closed behavior when env
vars are missing, and correct error-surfacing when Twilio's API rejects
credentials (mocked, so this stays deterministic and network-independent;
the actual HTTP call is Twilio's own SDK code, not ours, so mocking at the
Client boundary is testing our error handling, not re-testing Twilio)."""
from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

from app.services.twilio_verification import TwilioVerificationError, verify_credentials


def test_verify_fails_closed_when_unconfigured(monkeypatch):
    monkeypatch.delenv("ACC_TWILIO_ACCOUNT_SID", raising=False)
    monkeypatch.delenv("ACC_TWILIO_AUTH_TOKEN", raising=False)
    monkeypatch.delenv("ACC_TWILIO_FROM_NUMBER", raising=False)
    with pytest.raises(TwilioVerificationError, match="Missing"):
        verify_credentials()


def test_verify_rejects_bad_credentials(monkeypatch):
    """Presence of env vars alone isn't enough — Twilio itself must
    confirm the credentials, and a rejection must surface as
    TwilioVerificationError, not a raw SDK exception or a silent pass."""
    from twilio.base.exceptions import TwilioRestException

    monkeypatch.setenv("ACC_TWILIO_ACCOUNT_SID", "AC" + "0" * 32)
    monkeypatch.setenv("ACC_TWILIO_AUTH_TOKEN", "fake-auth-token-00000000000000")
    monkeypatch.setenv("ACC_TWILIO_FROM_NUMBER", "+15550000000")

    fake_client = MagicMock()
    fake_client.api.accounts.return_value.fetch.side_effect = TwilioRestException(
        status=401, uri="/Accounts", msg="Authenticate"
    )
    with patch("twilio.rest.Client", return_value=fake_client):
        with pytest.raises(TwilioVerificationError, match="rejected"):
            verify_credentials()


def test_verify_rejects_from_number_not_on_account(monkeypatch):
    monkeypatch.setenv("ACC_TWILIO_ACCOUNT_SID", "AC" + "0" * 32)
    monkeypatch.setenv("ACC_TWILIO_AUTH_TOKEN", "fake-auth-token-00000000000000")
    monkeypatch.setenv("ACC_TWILIO_FROM_NUMBER", "+15550000000")

    fake_client = MagicMock()
    fake_client.api.accounts.return_value.fetch.return_value = MagicMock(status="active")
    fake_client.incoming_phone_numbers.list.return_value = []
    with patch("twilio.rest.Client", return_value=fake_client):
        with pytest.raises(TwilioVerificationError, match="not a phone number"):
            verify_credentials()


def test_verify_succeeds_with_valid_credentials_and_owned_number(monkeypatch):
    monkeypatch.setenv("ACC_TWILIO_ACCOUNT_SID", "AC" + "0" * 32)
    monkeypatch.setenv("ACC_TWILIO_AUTH_TOKEN", "fake-auth-token-00000000000000")
    monkeypatch.setenv("ACC_TWILIO_FROM_NUMBER", "+15550000000")

    fake_client = MagicMock()
    fake_client.api.accounts.return_value.fetch.return_value = MagicMock(status="active")
    fake_client.incoming_phone_numbers.list.return_value = [MagicMock(capabilities={"sms": True})]
    with patch("twilio.rest.Client", return_value=fake_client):
        report = verify_credentials()
    assert report["account_status"] == "active"
    assert report["from_number"] == "+15550000000"
