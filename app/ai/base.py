"""Provider-agnostic interface for AI / LLM services."""

from abc import ABC, abstractmethod
import time
from typing import Any, Callable, Iterator, Optional
from app.ai.exceptions import (
    AIAuthenticationError,
    AIConnectionError,
    AIError,
    AIModelError,
    AIProviderError,
    AIRateLimitError,
    AITimeoutError,
)
from app.ai.models import ChatChunk, ChatMessage, ChatResponse, ToolCall
from app.logging import get_logger

logger = get_logger("ai.provider")


class BaseAIProvider(ABC):
    """Abstract interface defining required methods for all LLM providers."""

    @property
    @abstractmethod
    def name(self) -> str:
        """Provider identifier name (e.g. 'openai', 'gemini', 'anthropic', 'ollama', 'mock')."""
        pass

    @abstractmethod
    def is_available(self) -> bool:
        """Check if provider credentials and network connectivity are operational."""
        pass

    def supports_tools(self) -> bool:
        """Check if provider supports native function/tool calling."""
        return True

    @abstractmethod
    def generate(
        self,
        messages: list[ChatMessage],
        tools: Optional[list[dict[str, Any]]] = None,
        system_instruction: Optional[str] = None,
        **kwargs: Any,
    ) -> ChatResponse:
        """Generate a response synchronously given message history, tools, and system instructions."""
        pass

    def generate_stream(
        self,
        messages: list[ChatMessage],
        tools: Optional[list[dict[str, Any]]] = None,
        system_instruction: Optional[str] = None,
        **kwargs: Any,
    ) -> Iterator[ChatChunk]:
        """Stream response chunks where supported.
        
        Default fallback implementation wraps generate() in a single yielded chunk.
        """
        response = self.generate(
            messages=messages,
            tools=tools,
            system_instruction=system_instruction,
            **kwargs,
        )
        yield ChatChunk(
            content_delta=response.content,
            tool_calls_delta=response.tool_calls or None,
            finish_reason=response.finish_reason,
        )

    def execute_with_retry(
        self,
        func: Callable[[], Any],
        max_retries: int = 3,
        backoff_seconds: float = 1.0,
    ) -> Any:
        """Execute network call with exponential backoff on transient errors."""
        last_error = None
        delay = backoff_seconds
        for attempt in range(1, max_retries + 1):
            try:
                return func()
            except (AIRateLimitError, AIConnectionError, AITimeoutError) as transient_err:
                last_error = transient_err
                logger.warning(
                    f"Transient AI provider error (attempt {attempt}/{max_retries}): {transient_err}. Retrying in {delay:.1f}s...",
                    event="ai_retry",
                )
                if attempt < max_retries:
                    time.sleep(delay)
                    delay *= 2
            except Exception as permanent_err:
                raise permanent_err

        if last_error:
            raise last_error
