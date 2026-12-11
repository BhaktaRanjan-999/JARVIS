"""Google Gemini provider adapter."""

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

logger = get_logger("ai.gemini")


class GeminiProvider(BaseAIProvider):
    """Adapter for Google Gemini API."""

    def __init__(self, settings: AISettings):
        self.settings = settings
        self.api_key = settings.gemini_api_key or settings.api_key
        self.model = settings.model or "gemini-1.5-pro"
        self.timeout = settings.timeout_seconds
        self.base_url = (
            settings.api_endpoint
            or settings.api_base_url
            or "https://generativelanguage.googleapis.com/v1beta"
        ).rstrip("/")

    @property
    def name(self) -> str:
        return "gemini"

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
            raise AIAuthenticationError("Google Gemini API key is missing or not configured.")

        endpoint = f"{self.base_url}/models/{self.model}:generateContent?key={self.api_key}"

        contents = []
        for msg in messages:
            role = "user" if msg.role in ("user", "system") else "model"
            contents.append({
                "role": role,
                "parts": [{"text": msg.content or ""}],
            })

        req_body: dict[str, Any] = {"contents": contents}
        if system_instruction:
            req_body["systemInstruction"] = {"parts": [{"text": system_instruction}]}

        def _call_api() -> requests.Response:
            try:
                resp = requests.post(endpoint, json=req_body, timeout=self.timeout)
                if resp.status_code == 400:
                    raise AIModelError(f"Gemini Bad Request: {resp.text}")
                elif resp.status_code == 403:
                    raise AIAuthenticationError(f"Gemini API key invalid: {resp.text}")
                elif resp.status_code == 429:
                    raise AIRateLimitError(f"Gemini rate limit exceeded: {resp.text}")
                elif resp.status_code >= 500:
                    raise AIConnectionError(f"Gemini service error: {resp.text}")
                resp.raise_for_status()
                return resp
            except requests.Timeout as te:
                raise AITimeoutError(f"Gemini request timed out: {te}")
            except requests.ConnectionError as ce:
                raise AIConnectionError(f"Could not connect to Gemini: {ce}")

        response = self.execute_with_retry(_call_api, max_retries=self.settings.retry_count)

        try:
            data = response.json()
            candidate = data["candidates"][0]
            parts = candidate["content"].get("parts", [])
            text_parts = [p.get("text", "") for p in parts if "text" in p]
            return ChatResponse(
                content="".join(text_parts),
                finish_reason=candidate.get("finishReason", "stop"),
                raw_response=data,
            )
        except Exception as e:
            raise AIModelError(f"Malformed Gemini response: {e}")
