"""Chat and messaging provider abstraction (Discord, Slack, Teams)."""

from datetime import datetime, timezone
from typing import Optional
from pydantic import BaseModel, Field
from app.integrations.base import BaseIntegrationProvider, IntegrationStatus
from app.logging import get_logger

logger = get_logger("integrations.chat")


class ChatMessageItem(BaseModel):
    id: str
    channel_id: str
    author: str
    content: str
    timestamp: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


class ChatMessagingProvider(BaseIntegrationProvider):
    """Messaging integration adapter for Discord and chat channels."""

    def __init__(self, platform: str = "discord"):
        self.platform = platform
        self._channels: list[str] = ["general", "development", "alerts"]
        self._history: dict[str, list[ChatMessageItem]] = {
            "general": [
                ChatMessageItem(id="m1", channel_id="general", author="dev_lead", content="Daily standup at 10 AM."),
            ],
            "development": [
                ChatMessageItem(id="m2", channel_id="development", author="bot", content="Build #42 passed successfully."),
            ],
            "alerts": [],
        }

    @property
    def name(self) -> str:
        return f"{self.platform}_chat"

    @property
    def service_type(self) -> str:
        return "chat_messaging"

    def is_available(self) -> bool:
        return True

    def get_status(self) -> IntegrationStatus:
        return IntegrationStatus(
            name=self.name,
            service_type=self.service_type,
            is_available=True,
            is_authenticated=True,
            details=f"Connected channels: {', '.join(self._channels)}",
        )

    def list_channels(self) -> list[str]:
        return list(self._channels)

    def read_messages(self, channel_id: str, limit: int = 10) -> list[ChatMessageItem]:
        return self._history.get(channel_id, [])[:limit]

    def send_message(self, channel_id: str, text: str) -> bool:
        """Send a message to a channel. Caller tool must enforce confirmation!"""
        if channel_id not in self._channels:
            logger.warning(f"Attempted sending message to unknown channel '{channel_id}'")
            return False

        item = ChatMessageItem(
            id=f"msg_{datetime.now(timezone.utc).timestamp()}",
            channel_id=channel_id,
            author="JARVIS",
            content=text,
        )
        self._history.setdefault(channel_id, []).append(item)
        logger.info(f"Dispatched chat message to #{channel_id}: '{text}'", event="chat_message_sent")
        return True
