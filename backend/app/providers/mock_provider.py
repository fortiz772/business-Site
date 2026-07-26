from __future__ import annotations

import uuid
from typing import Optional

from app.models.notification import NotificationDelivery, NotificationEvent
from app.providers.base import NotificationProvider, ProviderSendResult


class MockNotificationProvider(NotificationProvider):
    """Default provider for tests and local dev. Records everything it
    would have sent so tests/UI can assert on it without any network I/O.
    """

    name = "mock"

    def __init__(self) -> None:
        self.sent: list[dict] = []
        self.force_failure = False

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
        if self.force_failure:
            return ProviderSendResult(success=False, error="mock_forced_failure", retryable=True)

        message_id = f"mock-{uuid.uuid4()}"
        self.sent.append(
            {
                "destination": destination_plaintext,
                "subject": rendered_subject,
                "body_text": rendered_body_text,
                "message_id": message_id,
            }
        )
        return ProviderSendResult(
            success=True,
            provider_message_id=message_id,
            receipt={"provider": "mock", "accepted": True},
        )
