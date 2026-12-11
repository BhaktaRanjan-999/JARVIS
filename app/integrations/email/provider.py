"""Email integration provider abstraction."""

from datetime import datetime, timezone
from typing import Optional
from pydantic import BaseModel, Field
from app.integrations.base import BaseIntegrationProvider, IntegrationStatus
from app.logging import get_logger

logger = get_logger("integrations.email")


class EmailMessage(BaseModel):
    id: str
    sender: str
    recipient: str
    subject: str
    body: str
    timestamp: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    read: bool = False


class EmailProvider(BaseIntegrationProvider):
    """Provider-independent email integration service."""

    def __init__(self, username: Optional[str] = None):
        self.username = username or "user@example.com"
        self._inbox: list[EmailMessage] = [
            EmailMessage(id="msg_1", sender="team@github.com", recipient=self.username, subject="Security alert on repo", body="Dependabot alert: update pydantic."),
            EmailMessage(id="msg_2", sender="notifications@server.com", recipient=self.username, subject="Weekly report", body="Server uptime was 99.98% this week."),
        ]
        self._sent: list[EmailMessage] = []

    @property
    def name(self) -> str:
        return "email"

    @property
    def service_type(self) -> str:
        return "messaging"

    def is_available(self) -> bool:
        return True

    def get_status(self) -> IntegrationStatus:
        return IntegrationStatus(
            name=self.name,
            service_type=self.service_type,
            is_available=True,
            is_authenticated=True,
            details=f"Connected as {self.username}",
        )

    def read_emails(self, limit: int = 10) -> list[EmailMessage]:
        return self._inbox[:limit]

    def search_emails(self, query: str) -> list[EmailMessage]:
        q = query.lower()
        return [m for m in self._inbox if q in m.subject.lower() or q in m.body.lower()]

    def draft_email(self, recipient: str, subject: str, body: str) -> EmailMessage:
        msg = EmailMessage(id=f"draft_{len(self._inbox)+1}", sender=self.username, recipient=recipient, subject=subject, body=body)
        logger.info(f"Created email draft to {recipient} with subject '{subject}'", event="email_draft_created")
        return msg

    def send_email(self, recipient: str, subject: str, body: str) -> bool:
        """Send email. NOTE: The caller tool must enforce CONFIRM_REQUIRED before invoking this method."""
        msg = EmailMessage(id=f"sent_{len(self._sent)+1}", sender=self.username, recipient=recipient, subject=subject, body=body)
        self._sent.append(msg)
        logger.info(f"Dispatched email to {recipient} with subject '{subject}'", event="email_sent")
        return True
