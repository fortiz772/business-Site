from __future__ import annotations

import uuid
from typing import Optional

from app.models.notification import NotificationDelivery, NotificationEvent
from app.providers.base import NotificationProvider, ProviderSendResult


class InAppNotificationProvider(NotificationProvider):
    """In-app delivery is just a durable row in NotificationDelivery/
    NotificationEvent — 'sending' means marking it delivered so it shows in
    the notification inbox. Always available, never a mock in the sense of
    faking failure.
    """

    name = "in_app"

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
        return ProviderSendResult(
            success=True,
            provider_message_id=f"inapp-{uuid.uuid4()}",
            receipt={"provider": "in_app", "inbox": True},
        )
