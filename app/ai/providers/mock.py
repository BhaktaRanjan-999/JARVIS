"""Mock / offline AI provider for testing and fallback operation."""

from typing import Any, Optional
from app.ai.base import BaseAIProvider
from app.ai.models import ChatMessage, ChatResponse
from app.logging import get_logger

logger = get_logger("ai.mock")


class MockAIProvider(BaseAIProvider):
    """Offline mock AI provider for testing, zero-configuration runs, and fallback."""

    def __init__(self, default_reply: str = "JARVIS systems operational. Foundation active."):
        self.default_reply = default_reply

    @property
    def name(self) -> str:
        return "mock"

    def is_available(self) -> bool:
        return True

    def generate(
        self,
        messages: list[ChatMessage],
        tools: Optional[list[dict[str, Any]]] = None,
        **kwargs: Any,
    ) -> ChatResponse:
        logger.info("Generating response with Mock AI provider", event="mock_generation")
        last_user_message = next((m.content for m in reversed(messages) if m.role == "user"), "")
        content = f"JARVIS: Received '{last_user_message}'. {self.default_reply}"
        return ChatResponse(content=content, finish_reason="stop")
