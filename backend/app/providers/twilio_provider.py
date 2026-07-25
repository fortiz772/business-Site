from __future__ import annotations

import os
from typing import Optional

from app.config import get_settings
from app.models.notification import NotificationDelivery, NotificationEvent
from app.providers.base import NotificationProvider, ProviderSendResult


class TwilioSMSProvider(NotificationProvider):
    """Sends SMS via Twilio. Credentials come only from environment
    variables (see README.md "Connecting Twilio"), never from source, logs,
    or prompts. Disabled by default until ACC_TWILIO_ENABLED=true and all
    three env vars are present.
    """

    name = "twilio_sms"

    def __init__(self) -> None:
        self.settings = get_settings()

    def _client_and_from(self):
        from twilio.rest import Client

        sid = os.environ.get(self.settings.twilio_account_sid_env_var)
        token = os.environ.get(self.settings.twilio_auth_token_env_var)
        from_number = os.environ.get(self.settings.twilio_from_number_env_var)
        if not (sid and token and from_number):
            raise RuntimeError(
                "Twilio not configured: set "
                f"{self.settings.twilio_account_sid_env_var}, "
                f"{self.settings.twilio_auth_token_env_var}, "
                f"{self.settings.twilio_from_number_env_var} (see README.md)."
            )
        return Client(sid, token), from_number

    def health_check(self) -> tuple[bool, str]:
        if not self.settings.twilio_enabled:
            return False, "twilio_disabled"
        try:
            self._client_and_from()
        except Exception as exc:  # noqa: BLE001
            return False, f"twilio_credentials_error: {exc}"
        return True, "ok"

    def send(
        self,
        *,
        event: NotificationEvent,
        delivery: NotificationDelivery,
        destination_plaintext: str,
        rendered_subject: str,
        rendered_body_text: str,
        rendered_body_html: Optional[str] = None,
    ) -> ProviderSendResult:
        if not self.settings.twilio_enabled:
            return ProviderSendResult(success=False, error="twilio_disabled", retryable=False)

        try:
            client, from_number = self._client_and_from()
            message = client.messages.create(
                to=destination_plaintext,
                from_=from_number,
                body=rendered_body_text,
                status_callback=f"{self.settings.dashboard_base_url}/api/webhooks/twilio-status",
            )
            return ProviderSendResult(
                success=True,
                provider_message_id=message.sid,
                receipt={"provider": "twilio", "status": message.status},
            )
        except Exception as exc:  # noqa: BLE001
            return ProviderSendResult(success=False, error=str(exc), retryable=True)
