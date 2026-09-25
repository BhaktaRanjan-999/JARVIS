"""Provider-agnostic interface for AI / LLM services."""

from abc import ABC, abstractmethod
from typing import Any, Optional
from app.ai.models import ChatMessage, ChatResponse


class BaseAIProvider(ABC):
    """Abstract interface defining required methods for all LLM providers."""

    @property
    @abstractmethod
    def name(self) -> str:
        """Provider identifier name."""
        pass

    @abstractmethod
    def is_available(self) -> bool:
        """Check if provider credentials and network connectivity are operational."""
        pass

    @abstractmethod
    def generate(
        self,
        messages: list[ChatMessage],
        tools: Optional[list[dict[str, Any]]] = None,
        **kwargs: Any,
    ) -> ChatResponse:
        """Generate a response synchronously given message history and optional tools."""
        pass
