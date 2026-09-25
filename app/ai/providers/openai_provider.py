"""OpenAI AI Provider implementation placeholder.

[PLACEHOLDER] To be fully implemented in AI integration phase.
"""

from typing import Any, Optional
from app.ai.base import BaseAIProvider
from app.ai.models import ChatMessage, ChatResponse
from app.config.settings import AISettings
from app.logging import get_logger

logger = get_logger("ai.openai")


class OpenAIProvider(BaseAIProvider):
    """OpenAI API provider placeholder."""

    def __init__(self, settings: AISettings):
        self.settings = settings
        self.api_key = settings.openai_api_key

    @property
    def name(self) -> str:
        return "openai"

    def is_available(self) -> bool:
        return bool(self.api_key)

    def generate(
        self,
        messages: list[ChatMessage],
        tools: Optional[list[dict[str, Any]]] = None,
        **kwargs: Any,
    ) -> ChatResponse:
        if not self.is_available():
            raise RuntimeError("OpenAI API key is missing. Configure JARVIS_AI__OPENAI_API_KEY in .env.")
        raise NotImplementedError("OpenAI provider integration will be connected in next phase.")
