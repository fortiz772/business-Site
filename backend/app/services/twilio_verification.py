"""Real Twilio credential verification.

Twilio's own account_sid/auth_token/from_number are configured via
environment variables (see README.md "Connecting Twilio") rather than a
per-user OAuth connection — the notification service sends *your own*
verified phone number, it isn't reading per-user Twilio data the way the
Email/Calendar/Portfolio agents read per-user Google/Plaid data. This
module actually calls Twilio's API to confirm those env vars are correct
before /ready or a manual "verify" action reports Twilio as healthy —
presence of the env vars alone doesn't mean they're valid.
"""
from __future__ import annotations

import os

from app.config import get_settings


class TwilioVerificationError(Exception):
    pass


def verify_credentials() -> dict:
    """Returns a small report; raises TwilioVerificationError on any
    real failure (bad credentials, from_number not owned by the account)."""
    settings = get_settings()
    sid = os.environ.get(settings.twilio_account_sid_env_var)
    token = os.environ.get(settings.twilio_auth_token_env_var)
    from_number = os.environ.get(settings.twilio_from_number_env_var)

    if not (sid and token and from_number):
        raise TwilioVerificationError(
            f"Missing {settings.twilio_account_sid_env_var}, {settings.twilio_auth_token_env_var}, "
            f"or {settings.twilio_from_number_env_var}."
        )

    from twilio.base.exceptions import TwilioRestException
    from twilio.rest import Client

    client = Client(sid, token)

    try:
        account = client.api.accounts(sid).fetch()
    except TwilioRestException as exc:
        raise TwilioVerificationError(f"Twilio rejected these credentials: {exc.msg}") from exc

    try:
        owned_numbers = client.incoming_phone_numbers.list(phone_number=from_number, limit=1)
    except TwilioRestException as exc:
        raise TwilioVerificationError(f"Could not look up {from_number}: {exc.msg}") from exc

    if not owned_numbers:
        raise TwilioVerificationError(f"{from_number} is not a phone number on this Twilio account.")

    return {
        "account_sid": sid,
        "account_status": account.status,
        "from_number": from_number,
        "from_number_capabilities": owned_numbers[0].capabilities,
    }
