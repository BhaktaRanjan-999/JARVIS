"""Tests for central ToolRouter execution flow, tool invocations, and invalid calls."""

import pytest
from app.ai.models import AIIntent, ChatResponse, RouterResponse, ToolCall
from app.ai.providers.mock import MockAIProvider
from app.ai.router import ToolRouter
from app.config.settings import SecuritySettings
from app.security.permissions import PermissionLevel
from app.security.policy import SecurityManager
from app.tools.builtin.echo import EchoTool
from app.tools.builtin.system_info import SystemInfoTool
from app.tools.registry import ToolRegistry


@pytest.fixture
def router_setup():
    """Setup a standard ToolRouter with builtin tools and safe security manager."""
    registry = ToolRegistry()
    registry.register(EchoTool())
    registry.register(SystemInfoTool())

    sec_settings = SecuritySettings(
        default_permission="SAFE_EXECUTE",
        require_confirmation=False,
        restricted_execution=True,
    )
    security_mgr = SecurityManager(settings=sec_settings)
    mock_ai = MockAIProvider()

    router = ToolRouter(
        ai_provider=mock_ai,
        tool_registry=registry,
        security_manager=security_mgr,
    )
    return {"router": router, "mock_ai": mock_ai, "registry": registry}


def test_tool_calling_complete_flow(router_setup):
    """Verify flow: User command -> AI -> Tool call -> Execution -> Result -> AI final response."""
    router = router_setup["router"]

    response: RouterResponse = router.route_command("Echo Hello from testing")

    assert response.intent == AIIntent.TOOL_CALL
    assert len(response.tool_calls) == 1
    assert response.tool_calls[0].name == "echo"
    assert response.tool_calls[0].arguments["message"] == "Hello from testing"
    assert len(response.tool_results) == 1
    assert response.tool_results[0]["success"] is True
    # Verify AI synthesized final response with tool result
    assert "Hello from testing" in response.content


def test_system_info_tool_invocation(router_setup):
    """Verify system_info tool execution through router."""
    router = router_setup["router"]

    response: RouterResponse = router.route_command("Run system info")

    assert response.intent == AIIntent.TOOL_CALL
    assert response.tool_calls[0].name == "system_info"
    assert response.tool_results[0]["success"] is True
    assert "os" in response.tool_results[0]["data"]


def test_invalid_unregistered_tool_call(router_setup):
    """Verify router handles attempts to invoke tools that are not in the registry."""
    router = router_setup["router"]
    mock_ai = router_setup["mock_ai"]

    # Queue an AI response requesting a non-existent tool
    mock_ai.queue_response(
        ChatResponse(
            content=None,
            tool_calls=[ToolCall(name="unregistered_phantom_tool", arguments={})],
            finish_reason="tool_calls",
        )
    )

    response: RouterResponse = router.route_command("Use phantom tool")

    assert response.intent == AIIntent.REFUSAL
    assert "not recognized or available" in response.content


def test_tool_argument_validation_failure(router_setup):
    """Verify router handles invalid arguments that fail Pydantic schema validation."""
    router = router_setup["router"]
    mock_ai = router_setup["mock_ai"]

    # EchoTool requires 'message: str'. Pass wrong types or missing fields
    mock_ai.queue_response(
        ChatResponse(
            content=None,
            tool_calls=[ToolCall(name="echo", arguments={"repeat": "not_an_int"})],
            finish_reason="tool_calls",
        )
    )

    response: RouterResponse = router.route_command("Invoke echo with bad arguments")

    assert response.intent == AIIntent.TOOL_CALL
    assert response.tool_results[0]["success"] is False
    assert "Validation failed" in response.content or "failed to execute" in response.content
