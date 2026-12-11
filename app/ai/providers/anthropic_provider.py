"""Anthropic Claude provider adapter."""

import json
from typing import Any, Optional
import requests

from app.ai.base import BaseAIProvider
from app.ai.exceptions import (
    AIAuthenticationError,
    AIConnectionError,
    AIError,
    AIModelError,
    AIRateLimitError,
    AITimeoutError,
)
from app.ai.models import ChatMessage, ChatResponse, ToolCall
from app.config.settings import AISettings
from app.logging import get_logger

logger = get_logger("ai.anthropic")


class AnthropicProvider(BaseAIProvider):
    """Adapter for Anthropic Claude Messages API."""

    def __init__(self, settings: AISettings):
        self.settings = settings
        self.api_key = settings.anthropic_api_key or settings.api_key
        self.model = settings.model or "claude-3-5-sonnet-20241022"
        self.timeout = settings.timeout_seconds
        self.endpoint = (
            settings.api_endpoint
            or settings.api_base_url
            or "https://api.anthropic.com/v1"
        ).rstrip("/") + "/messages"

    @property
    def name(self) -> str:
        return "anthropic"

    def is_available(self) -> bool:
        return bool(self.api_key)

    def supports_tools(self) -> bool:
        return True

    def generate(
        self,
        messages: list[ChatMessage],
        tools: Optional[list[dict[str, Any]]] = None,
        system_instruction: Optional[str] = None,
        **kwargs: Any,
    ) -> ChatResponse:
        if not self.is_available():
            raise AIAuthenticationError("Anthropic API key is missing or not configured.")

        anthropic_messages = []
        for msg in messages:
            if msg.role != "system":
                anthropic_messages.append({
                    "role": "user" if msg.role in ("user", "tool") else "assistant",
                    "content": msg.content or "",
                })

        req_body: dict[str, Any] = {
            "model": self.model,
            "messages": anthropic_messages,
            "max_tokens": self.settings.max_tokens,
            "temperature": self.settings.temperature,
        }
        if system_instruction:
            req_body["system"] = system_instruction

        headers = {
            "x-api-key": self.api_key,
            "anthropic-version": "2023-06-01",
            "content-type": "application/json",
        }

        def _call_api() -> requests.Response:
            try:
                resp = requests.post(self.endpoint, json=req_body, headers=headers, timeout=self.timeout)
                if resp.status_code == 401:
                    raise AIAuthenticationError(f"Anthropic Authentication Failed: {resp.text}")
                elif resp.status_code == 429:
                    raise AIRateLimitError(f"Anthropic Rate Limit Exceeded: {resp.text}")
                elif resp.status_code in (400, 404):
                    raise AIModelError(f"Anthropic Error: {resp.text}")
                elif resp.status_code >= 500:
                    raise AIConnectionError(f"Anthropic Server Error: {resp.text}")
                resp.raise_for_status()
                return resp
            except requests.Timeout as te:
                raise AITimeoutError(f"Anthropic timeout: {te}")
            except requests.ConnectionError as ce:
                raise AIConnectionError(f"Could not connect to Anthropic: {ce}")

        response = self.execute_with_retry(_call_api, max_retries=self.settings.retry_count)

        try:
            data = response.json()
            content_blocks = data.get("content", [])
            text_blocks = [b.get("text", "") for b in content_blocks if b.get("type") == "text"]
            return ChatResponse(
                content="".join(text_blocks),
                finish_reason=data.get("stop_reason", "stop"),
                raw_response=data,
            )
        except Exception as e:
            raise AIModelError(f"Malformed Anthropic response: {e}")
