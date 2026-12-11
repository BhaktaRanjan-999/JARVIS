"""Local Ollama provider adapter."""

import json
from typing import Any, Optional
import requests

from app.ai.base import BaseAIProvider
from app.ai.exceptions import (
    AIConnectionError,
    AIError,
    AIModelError,
    AITimeoutError,
)
from app.ai.models import ChatMessage, ChatResponse, ToolCall
from app.config.settings import AISettings
from app.logging import get_logger

logger = get_logger("ai.ollama")


class OllamaProvider(BaseAIProvider):
    """Adapter for local Ollama instances."""

    def __init__(self, settings: AISettings):
        self.settings = settings
        self.base_url = (settings.ollama_base_url or "http://localhost:11434").rstrip("/")
        self.endpoint = f"{self.base_url}/api/chat"
        self.model = settings.model or "llama3"
        self.timeout = settings.timeout_seconds

    @property
    def name(self) -> str:
        return "ollama"

    def is_available(self) -> bool:
        try:
            r = requests.get(f"{self.base_url}/api/tags", timeout=2.0)
            return r.status_code == 200
        except Exception:
            return False

    def supports_tools(self) -> bool:
        return True

    def generate(
        self,
        messages: list[ChatMessage],
        tools: Optional[list[dict[str, Any]]] = None,
        system_instruction: Optional[str] = None,
        **kwargs: Any,
    ) -> ChatResponse:
        ollama_messages = []
        if system_instruction:
            ollama_messages.append({"role": "system", "content": system_instruction})

        for msg in messages:
            ollama_messages.append({"role": msg.role, "content": msg.content or ""})

        req_body: dict[str, Any] = {
            "model": self.model,
            "messages": ollama_messages,
            "stream": False,
        }

        try:
            resp = requests.post(self.endpoint, json=req_body, timeout=self.timeout)
            if resp.status_code == 404:
                raise AIModelError(f"Ollama model '{self.model}' not found locally.")
            resp.raise_for_status()
            data = resp.json()
            message = data.get("message", {})
            return ChatResponse(
                content=message.get("content", ""),
                finish_reason="stop",
                raw_response=data,
            )
        except requests.Timeout as te:
            raise AITimeoutError(f"Ollama request timed out after {self.timeout}s: {te}")
        except requests.ConnectionError as ce:
            raise AIConnectionError(f"Cannot reach local Ollama server at {self.base_url}: {ce}")
        except Exception as e:
            raise AIModelError(f"Error communicating with Ollama: {e}")
