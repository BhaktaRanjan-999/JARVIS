"""Tests for error handling during AI reasoning failures and tool execution faults."""

from typing import Type
import pytest
from pydantic import BaseModel

from app.ai.exceptions import AIProviderError, AIRateLimitError
from app.ai.models import AIIntent, ChatResponse, RouterResponse, ToolCall
from app.ai.providers.mock import MockAIProvider
from app.ai.router import ToolRouter
from app.security.permissions import PermissionLevel
from app.tools.base import BaseTool, ToolResult
from app.tools.registry import ToolRegistry


class EmptyFailureInput(BaseModel):
    """Empty schema for testing."""
    pass


class FaultyCrashingTool(BaseTool):
    """Test tool that raises an unexpected exception during execution."""

    @property
    def name(self) -> str:
        return "faulty_tool"

    @property
    def description(self) -> str:
        return "Crashing tool for fault injection testing."

    @property
    def required_permission(self) -> PermissionLevel:
        return PermissionLevel.SAFE_EXECUTE

    @property
    def input_schema(self) -> Type[BaseModel]:
        return EmptyFailureInput

    def execute(self, params: BaseModel) -> ToolResult:
        raise RuntimeError("Simulated physical device crash!")


class FailingResultTool(BaseTool):
    """Test tool that returns a safe ToolResult.fail() failure."""

    @property
    def name(self) -> str:
        return "failing_result_tool"

    @property
    def description(self) -> str:
        return "Tool returning error result."

    @property
    def required_permission(self) -> PermissionLevel:
        return PermissionLevel.SAFE_EXECUTE

    @property
    def input_schema(self) -> Type[BaseModel]:
        return EmptyFailureInput

    def execute(self, params: BaseModel) -> ToolResult:
        return ToolResult.fail("Connection to peripheral timed out.")


@pytest.fixture
def failure_setup():
    registry = ToolRegistry()
    registry.register(FaultyCrashingTool())
    registry.register(FailingResultTool())

    mock_ai = MockAIProvider()
    router = ToolRouter(ai_provider=mock_ai, tool_registry=registry)
    return {"router": router, "mock_ai": mock_ai}


def test_ai_provider_error_handling(failure_setup):
    """Verify router handles AI provider errors without crashing."""
    router = failure_setup["router"]
    mock_ai = failure_setup["mock_ai"]

    mock_ai.set_error(AIProviderError("Cloud LLM gateway timeout."))
    response: RouterResponse = router.route_command("Check status")

    assert response.intent == AIIntent.REFUSAL
    assert "error communicating with the AI reasoning engine" in response.content


def test_ai_rate_limit_handling(failure_setup):
    """Verify router handles AI rate limit exhaustion."""
    router = failure_setup["router"]
    mock_ai = failure_setup["mock_ai"]

    mock_ai.set_error(AIRateLimitError("Tokens per minute quota exceeded."))
    response: RouterResponse = router.route_command("Process query")

    assert response.intent == AIIntent.REFUSAL
    assert "error communicating with the AI" in response.content


def test_tool_crashing_handled_gracefully(failure_setup):
    """Verify tool that raises an unexpected exception is caught and reported safely."""
    router = failure_setup["router"]
    mock_ai = failure_setup["mock_ai"]

    mock_ai.queue_response(
        ChatResponse(
            content=None,
            tool_calls=[ToolCall(name="faulty_tool", arguments={})],
            finish_reason="tool_calls",
        )
    )

    response: RouterResponse = router.route_command("Run faulty tool")

    assert response.intent == AIIntent.TOOL_CALL
    assert response.tool_results[0]["success"] is False
    assert "failed to execute" in response.content.lower()


def test_tool_failure_result_reported(failure_setup):
    """Verify tool returning ToolResult.fail() is captured cleanly in results."""
    router = failure_setup["router"]
    mock_ai = failure_setup["mock_ai"]

    mock_ai.queue_response(
        ChatResponse(
            content=None,
            tool_calls=[ToolCall(name="failing_result_tool", arguments={})],
            finish_reason="tool_calls",
        )
    )

    response: RouterResponse = router.route_command("Run failing tool")

    assert response.intent == AIIntent.TOOL_CALL
    assert response.tool_results[0]["success"] is False
    assert "Connection to peripheral timed out" in response.content
