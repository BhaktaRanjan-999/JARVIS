"""Brain reasoning service orchestrating AI prompt generation and tool routing."""

from typing import Any, Optional
from app.ai.base import BaseAIProvider
from app.ai.models import ChatMessage, ChatResponse
from app.logging import get_logger
from app.security.policy import SecurityManager
from app.tools.registry import ToolRegistry

logger = get_logger("core.brain")


class BrainService:
    """Orchestrates conversations, context aggregation, AI calls, and tool execution."""

    def __init__(
        self,
        ai_provider: BaseAIProvider,
        tool_registry: ToolRegistry,
        security_manager: Optional[SecurityManager] = None,
    ):
        self.ai_provider = ai_provider
        self.tool_registry = tool_registry
        self.security_manager = security_manager

    def process_user_query(
        self,
        query: str,
        history: Optional[list[ChatMessage]] = None,
    ) -> str:
        """Process user text input, consult AI provider, and coordinate tool execution."""
        messages = list(history or [])
        messages.append(ChatMessage(role="user", content=query))

        tools_schema = self.tool_registry.get_function_declarations()
        response: ChatResponse = self.ai_provider.generate(messages, tools=tools_schema)

        # Handle any tool calls if model emitted them
        if response.tool_calls:
            for call in response.tool_calls:
                func_name = call.get("name", "")
                args = call.get("arguments", {})
                logger.info(f"AI requested execution of tool '{func_name}'", event="brain_tool_call")
                result = self.tool_registry.execute_tool(
                    func_name,
                    arguments=args,
                    security_manager=self.security_manager,
                )
                logger.info(f"Tool '{func_name}' result: success={result.success}", event="brain_tool_result")

        return response.content or "Query processed successfully."
