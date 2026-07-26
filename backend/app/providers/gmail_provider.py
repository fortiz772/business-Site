from __future__ import annotations

import base64
import json
import os
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from typing import Optional

from app.config import get_settings
from app.models.notification import NotificationDelivery, NotificationEvent
from app.providers.base import NotificationProvider, ProviderSendResult


class GmailNotificationProvider(NotificationProvider):
    """Sends via the Gmail API using a pre-authorized OAuth token.

    Credentials are read ONLY from environment variables at send time —
    never hardcoded, never logged, never passed to the LLM. See README.md
    "Connecting Gmail" for the one-time OAuth setup an operator runs
    themselves; this class assumes that has already produced a refresh
    token available via ACC_GMAIL_CREDENTIALS_JSON.
    """

    name = "gmail"

    def __init__(self) -> None:
        self.settings = get_settings()

    def _load_credentials(self):
        from google.oauth2.credentials import Credentials

        raw = os.environ.get(self.settings.gmail_credentials_json_env_var)
        if not raw:
            raise RuntimeError(
                f"Gmail not configured: set {self.settings.gmail_credentials_json_env_var} "
                "to the OAuth credentials JSON (see README.md)."
            )
        info = json.loads(raw)
        return Credentials.from_authorized_user_info(info)

    def health_check(self) -> tuple[bool, str]:
        if not self.settings.gmail_enabled:
            return False, "gmail_disabled"
        try:
            self._load_credentials()
        except Exception as exc:  # noqa: BLE001
            return False, f"gmail_credentials_error: {exc}"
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
        if not self.settings.gmail_enabled:
            return ProviderSendResult(success=False, error="gmail_disabled", retryable=False)

        try:
            from googleapiclient.discovery import build

            creds = self._load_credentials()
            service = build("gmail", "v1", credentials=creds)

            message = MIMEMultipart("alternative")
            message["to"] = destination_plaintext
            message["subject"] = rendered_subject
            message.attach(MIMEText(rendered_body_text, "plain"))
            if rendered_body_html:
                message.attach(MIMEText(rendered_body_html, "html"))

            raw = base64.urlsafe_b64encode(message.as_bytes()).decode()
            sent = service.users().messages().send(userId="me", body={"raw": raw}).execute()
            return ProviderSendResult(
                success=True,
                provider_message_id=sent.get("id"),
                receipt={"provider": "gmail", "threadId": sent.get("threadId")},
            )
        except Exception as exc:  # noqa: BLE001
            return ProviderSendResult(success=False, error=str(exc), retryable=True)
