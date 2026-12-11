"""OpenAI provider adapter supporting Chat Completions, tool calling, and streaming."""

import json
from typing import Any, Iterator, Optional
import requests

from app.ai.base import BaseAIProvider
from app.ai.exceptions import (
    AIAuthenticationError,
    AIConnectionError,
    AIError,
    AIModelError,
    AIRateLimitError,
    AITimeoutError,
    AIToolCallParseError,
)
from app.ai.models import ChatChunk, ChatMessage, ChatResponse, ToolCall
from app.config.settings import AISettings
from app.logging import get_logger

logger = get_logger("ai.openai")


class OpenAIProvider(BaseAIProvider):
    """Production adapter for OpenAI API and OpenAI-compatible endpoints."""

    def __init__(self, settings: AISettings):
        self.settings = settings
        self.api_key = settings.openai_api_key or settings.api_key
        self.endpoint = (
            settings.api_endpoint
            or settings.api_base_url
            or "https://api.openai.com/v1"
        ).rstrip("/") + "/chat/completions"
        self.model = settings.model or "gpt-4o"
        self.timeout = settings.timeout_seconds
        self.temperature = settings.temperature
        self.max_tokens = settings.max_tokens

    @property
    def name(self) -> str:
        return "openai"

    def is_available(self) -> bool:
        return bool(self.api_key)

    def supports_tools(self) -> bool:
        return True

    def _convert_messages(
        self, messages: list[ChatMessage], system_instruction: Optional[str] = None
    ) -> list[dict[str, Any]]:
        payload_messages = []
        if system_instruction:
            payload_messages.append({"role": "system", "content": system_instruction})

        for msg in messages:
            item: dict[str, Any] = {"role": msg.role, "content": msg.content or ""}
            if msg.role == "assistant" and msg.tool_calls:
                item["tool_calls"] = [
                    {
                        "id": tc.id,
                        "type": "function",
                        "function": {
                            "name": tc.name,
                            "arguments": json.dumps(tc.arguments),
                        },
                    }
                    for tc in msg.tool_calls
                ]
            elif msg.role == "tool" and msg.tool_call_id:
                item["tool_call_id"] = msg.tool_call_id
                item["name"] = msg.name or "tool"
            payload_messages.append(item)

        return payload_messages

    def _convert_tools(self, tools: Optional[list[dict[str, Any]]]) -> Optional[list[dict[str, Any]]]:
        if not tools:
            return None
        converted = []
        for t in tools:
            if "type" in t and t.get("type") == "function":
                converted.append(t)
            elif "function" in t:
                converted.append({"type": "function", "function": t["function"]})
            else:
                converted.append({
                    "type": "function",
                    "function": {
                        "name": t.get("name", "unknown_tool"),
                        "description": t.get("description", ""),
                        "parameters": t.get("parameters", {}),
                    },
                })
        return converted

    def generate(
        self,
        messages: list[ChatMessage],
        tools: Optional[list[dict[str, Any]]] = None,
        system_instruction: Optional[str] = None,
        **kwargs: Any,
    ) -> ChatResponse:
        if not self.is_available():
            raise AIAuthenticationError("OpenAI API key is missing or not configured.")

        payload_msgs = self._convert_messages(messages, system_instruction)
        req_body: dict[str, Any] = {
            "model": self.model,
            "messages": payload_msgs,
            "temperature": self.temperature,
            "max_tokens": self.max_tokens,
        }

        converted_tools = self._convert_tools(tools)
        if converted_tools:
            req_body["tools"] = converted_tools
            req_body["tool_choice"] = "auto"

        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }

        def _call_api() -> requests.Response:
            try:
                resp = requests.post(
                    self.endpoint,
                    json=req_body,
                    headers=headers,
                    timeout=self.timeout,
                )
                if resp.status_code == 401:
                    raise AIAuthenticationError(f"OpenAI Authentication Failed: {resp.text}")
                elif resp.status_code == 429:
                    raise AIRateLimitError(f"OpenAI Rate Limit Exceeded: {resp.text}")
                elif resp.status_code in (400, 404):
                    raise AIModelError(f"OpenAI Model Error ({resp.status_code}): {resp.text}")
                elif resp.status_code >= 500:
                    raise AIConnectionError(f"OpenAI Server Error ({resp.status_code}): {resp.text}")
                resp.raise_for_status()
                return resp
            except requests.Timeout as te:
                raise AITimeoutError(f"OpenAI request timed out after {self.timeout}s: {te}")
            except requests.ConnectionError as ce:
                raise AIConnectionError(f"Could not connect to OpenAI at {self.endpoint}: {ce}")

        response = self.execute_with_retry(
            _call_api,
            max_retries=self.settings.retry_count,
        )

        try:
            data = response.json()
            choice = data["choices"][0]
            message = choice["message"]
            content = message.get("content")

            tool_calls: list[ToolCall] = []
            if "tool_calls" in message and message["tool_calls"]:
                for tc_dict in message["tool_calls"]:
                    fn = tc_dict.get("function", {})
                    fn_name = fn.get("name", "")
                    fn_args_raw = fn.get("arguments", "{}")
                    try:
                        args = json.loads(fn_args_raw) if isinstance(fn_args_raw, str) else fn_args_raw
                    except Exception as parse_err:
                        raise AIToolCallParseError(f"Failed parsing tool call arguments: {parse_err}")

                    tool_calls.append(
                        ToolCall(
                            id=tc_dict.get("id", f"call_{tc_dict.get('id', 'default')}"),
                            name=fn_name,
                            arguments=args,
                        )
                    )

            return ChatResponse(
                content=content,
                tool_calls=tool_calls,
                finish_reason=choice.get("finish_reason", "stop"),
                raw_response=data,
            )
        except (KeyError, IndexError, json.JSONDecodeError) as e:
            raise AIModelError(f"Malformed JSON response from OpenAI: {e}")

    def generate_stream(
        self,
        messages: list[ChatMessage],
        tools: Optional[list[dict[str, Any]]] = None,
        system_instruction: Optional[str] = None,
        **kwargs: Any,
    ) -> Iterator[ChatChunk]:
        if not self.is_available():
            raise AIAuthenticationError("OpenAI API key is missing or not configured.")

        payload_msgs = self._convert_messages(messages, system_instruction)
        req_body: dict[str, Any] = {
            "model": self.model,
            "messages": payload_msgs,
            "temperature": self.temperature,
            "max_tokens": self.max_tokens,
            "stream": True,
        }
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }

        try:
            resp = requests.post(
                self.endpoint,
                json=req_body,
                headers=headers,
                timeout=self.timeout,
                stream=True,
            )
            if resp.status_code == 401:
                raise AIAuthenticationError("Invalid API key.")
            elif resp.status_code == 429:
                raise AIRateLimitError("Rate limit exceeded.")
            resp.raise_for_status()

            for line in resp.iter_lines(decode_unicode=True):
                if not line or not line.startswith("data: "):
                    continue
                data_str = line[6:].strip()
                if data_str == "[DONE]":
                    break
                try:
                    chunk_json = json.loads(data_str)
                    delta = chunk_json["choices"][0].get("delta", {})
                    content_delta = delta.get("content")
                    finish_reason = chunk_json["choices"][0].get("finish_reason")
                    yield ChatChunk(content_delta=content_delta, finish_reason=finish_reason)
                except Exception:
                    continue
        except Exception as e:
            logger.error(f"Error during streaming OpenAI response: {e}")
            raise AIConnectionError(f"OpenAI stream interrupted: {e}")
