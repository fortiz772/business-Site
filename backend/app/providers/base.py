from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Optional

from app.models.notification import NotificationDelivery, NotificationEvent


@dataclass
class ProviderSendResult:
    success: bool
    provider_message_id: Optional[str] = None
    receipt: dict[str, Any] = field(default_factory=dict)
    error: Optional[str] = None
    retryable: bool = True


class NotificationProvider(ABC):
    """Common interface so a new transactional email/SMS provider can be
    added later without touching NotificationService (Section 3)."""

    name: str = "base"

    @abstractmethod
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
        raise NotImplementedError

    def health_check(self) -> tuple[bool, str]:
        return True, "ok"
