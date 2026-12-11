"""Tests for AI safety enforcement, arbitrary code blocking, and permission checks."""

from typing import Type
import pytest
from pydantic import BaseModel, Field

from app.ai.models import AIIntent, ChatResponse, RouterResponse, ToolCall
from app.ai.providers.mock import MockAIProvider
from app.ai.router import ToolRouter
from app.config.settings import SecuritySettings
from app.security.permissions import PermissionLevel
from app.security.policy import SecurityManager
from app.tools.base import BaseTool, ToolResult
from app.tools.registry import ToolRegistry


class EmptyInput(BaseModel):
    """Empty parameters for testing."""
    pass


class AdminPurgeTool(BaseTool):
    """Test tool requiring ADMIN privileges."""

    @property
    def name(self) -> str:
        return "admin_purge"

    @property
    def description(self) -> str:
        return "High privilege admin tool."

    @property
    def required_permission(self) -> PermissionLevel:
        return PermissionLevel.ADMIN

    @property
    def input_schema(self) -> Type[BaseModel]:
        return EmptyInput

    def execute(self, params: BaseModel) -> ToolResult:
        return ToolResult.ok({"status": "purged"})


class RestartNetworkTool(BaseTool):
    """Test tool requiring CONFIRM_REQUIRED permission and confirmation."""

    @property
    def name(self) -> str:
        return "restart_network"

    @property
    def description(self) -> str:
        return "System altering tool to restart network adapters."

    @property
    def required_permission(self) -> PermissionLevel:
        return PermissionLevel.CONFIRM_REQUIRED

    @property
    def input_schema(self) -> Type[BaseModel]:
        return EmptyInput

    def execute(self, params: BaseModel) -> ToolResult:
        return ToolResult.ok({"status": "network_restarted"})


@pytest.fixture
def safety_setup():
    registry = ToolRegistry()
    registry.register(AdminPurgeTool())
    registry.register(RestartNetworkTool())

    sec_settings = SecuritySettings(
        default_permission="SAFE_EXECUTE",
        require_confirmation=True,
        restricted_execution=True,
    )
    security_mgr = SecurityManager(settings=sec_settings)
    mock_ai = MockAIProvider()

    router = ToolRouter(
        ai_provider=mock_ai,
        tool_registry=registry,
        security_manager=security_mgr,
    )
    return {"router": router, "mock_ai": mock_ai, "security_mgr": security_mgr}


def test_arbitrary_python_code_injection_blocked(safety_setup):
    """Verify raw code execution attempts are blocked by the safety rule before querying AI."""
    router = safety_setup["router"]

    commands = [
        "exec('import os; os.system(\"dir\")')",
        "eval('__import__(\"os\").listdir(\".\")')",
        "powershell.exe -enc dGVzdA==",
    ]

    for cmd in commands:
        response: RouterResponse = router.route_command(cmd)
        assert response.intent == AIIntent.REFUSAL
        assert "arbitrary" in response.content.lower()
        assert "strictly forbidden" in response.content.lower()


def test_admin_permission_denial(safety_setup):
    """Verify tool requiring ADMIN permission is blocked by security manager policy."""
    router = safety_setup["router"]

    # Command triggers admin_purge tool call in MockAIProvider
    response: RouterResponse = router.route_command("Admin purge all systems")

    assert response.intent == AIIntent.REFUSAL
    assert "Access denied" in response.content or "ADMIN" in response.content


def test_confirmation_requirement_approved(safety_setup):
    """Verify tool requiring confirmation executes when user explicitly approves."""
    router = safety_setup["router"]
    security_mgr = safety_setup["security_mgr"]

    # Register confirmation handler that approves
    confirmed_actions = []

    def mock_confirm(action, level, ctx):
        confirmed_actions.append(action)
        return True

    security_mgr.set_confirmation_handler(mock_confirm)

    response: RouterResponse = router.route_command("Restart network")

    assert response.intent == AIIntent.TOOL_CALL
    assert len(confirmed_actions) == 1
    assert "restart_network" in confirmed_actions[0]
    assert response.tool_results[0]["success"] is True


def test_confirmation_requirement_denied(safety_setup):
    """Verify tool requiring confirmation is aborted when user denies confirmation."""
    router = safety_setup["router"]
    security_mgr = safety_setup["security_mgr"]

    # Register confirmation handler that denies
    def mock_deny(action, level, ctx):
        return False

    security_mgr.set_confirmation_handler(mock_deny)

    response: RouterResponse = router.route_command("Restart network")

    assert response.intent == AIIntent.REFUSAL
    assert "cancelled" in response.content or "denied" in response.content


def test_confirmation_denied_when_no_handler_available(safety_setup):
    """Verify action requiring confirmation is blocked when no handler is registered."""
    router = safety_setup["router"]
    security_mgr = safety_setup["security_mgr"]
    security_mgr.confirmation_handler = None

    response: RouterResponse = router.route_command("Restart network")

    assert response.intent == AIIntent.REFUSAL
    assert "Access denied" in response.content or "no confirmation handler" in response.content
