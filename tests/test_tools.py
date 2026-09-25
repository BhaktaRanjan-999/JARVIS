"""Unit tests for tool/skill architecture, validation, registry, and execution."""

import pytest
from pydantic import BaseModel, Field

from app.security.permissions import PermissionLevel
from app.security.policy import SecurityManager
from app.tools.base import BaseTool, ToolResult
from app.tools.builtin.echo import EchoTool
from app.tools.builtin.system_info import SystemInfoTool
from app.tools.registry import ToolRegistry


class CustomInput(BaseModel):
    num1: int
    num2: int


class AddTool(BaseTool):
    @property
    def name(self) -> str:
        return "calculator_add"

    @property
    def description(self) -> str:
        return "Adds two integers."

    @property
    def required_permission(self) -> PermissionLevel:
        return PermissionLevel.SAFE_EXECUTE

    @property
    def input_schema(self) -> type[BaseModel]:
        return CustomInput

    def execute(self, params: CustomInput) -> ToolResult:
        return ToolResult.ok(data={"sum": params.num1 + params.num2})


def test_custom_tool_execution():
    """Verify tool runs within safe boundary and returns structured result."""
    tool = AddTool()
    # Successful run
    res = tool.run({"num1": 10, "num2": 25})
    assert res.success is True
    assert res.data["sum"] == 35

    # Invalid input arguments
    res_err = tool.run({"num1": "not_an_int"})
    assert res_err.success is False
    assert "Validation failed" in res_err.error


def test_system_info_tool():
    """Verify built-in SystemInfoTool returns host OS details."""
    tool = SystemInfoTool()
    assert tool.required_permission == PermissionLevel.READ
    res = tool.run({"include_python": True})
    assert res.success is True
    assert "os" in res.data
    assert "python_version" in res.data


def test_echo_tool():
    """Verify built-in EchoTool repeats strings."""
    tool = EchoTool()
    assert tool.required_permission == PermissionLevel.SAFE_EXECUTE
    res = tool.run({"message": "Hello", "repeat": 3})
    assert res.success is True
    assert res.data["response"] == "Hello Hello Hello"


def test_tool_registry():
    """Verify registry methods and function declarations generation."""
    registry = ToolRegistry()
    tool = AddTool()
    registry.register(tool)

    assert registry.get("calculator_add") is tool
    assert len(registry.list_tools()) == 1

    declarations = registry.get_function_declarations()
    assert len(declarations) == 1
    assert declarations[0]["type"] == "function"
    assert declarations[0]["function"]["name"] == "calculator_add"

    assert registry.unregister("calculator_add") is True
    assert registry.get("calculator_add") is None


def test_tool_registry_security_enforcement(security_manager):
    """Verify registry enforces permissions via security manager during execution."""
    registry = ToolRegistry()
    registry.register(SystemInfoTool())

    # SystemInfo is READ, security_manager default is SAFE_EXECUTE -> passes
    res = registry.execute_tool("system_info", {"include_python": False}, security_manager=security_manager)
    assert res.success is True

    # Tool not found
    res_not_found = registry.execute_tool("non_existent", {}, security_manager=security_manager)
    assert res_not_found.success is False
    assert "not found in registry" in res_not_found.error
