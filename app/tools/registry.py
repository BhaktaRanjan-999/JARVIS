"""Tool registry with discovery, security policy validation, and execution routing."""

from typing import Any, Optional
from app.logging import get_logger
from app.security.policy import SecurityManager, SecurityError
from app.tools.base import BaseTool, ToolResult

logger = get_logger("tools.registry")


class ToolRegistry:
    """Central registry and executor for all available JARVIS tools."""

    def __init__(self):
        self._tools: dict[str, BaseTool] = {}

    def register(self, tool: BaseTool) -> None:
        """Register a new tool instance."""
        if tool.name in self._tools:
            logger.warning(f"Overwriting already registered tool '{tool.name}'", event="tool_overwrite")
        self._tools[tool.name] = tool
        logger.debug(
            f"Registered tool '{tool.name}' [Permission: {tool.required_permission.name}]",
            event="tool_registered",
            tool_name=tool.name,
            permission=tool.required_permission.name,
        )

    def unregister(self, name: str) -> bool:
        """Unregister a tool by name."""
        if name in self._tools:
            del self._tools[name]
            logger.debug(f"Unregistered tool '{name}'", event="tool_unregistered")
            return True
        return False

    def get(self, name: str) -> Optional[BaseTool]:
        """Retrieve a registered tool by name."""
        return self._tools.get(name)

    def list_tools(self) -> list[BaseTool]:
        """Return list of all registered tools."""
        return list(self._tools.values())

    def get_function_declarations(self) -> list[dict[str, Any]]:
        """Return provider-agnostic function definitions for all registered tools."""
        return [tool.to_function_definition() for tool in self._tools.values()]

    def execute_tool(
        self,
        name: str,
        arguments: dict[str, Any],
        security_manager: Optional[SecurityManager] = None,
    ) -> ToolResult:
        """Check security permissions and execute a tool safely."""
        tool = self.get(name)
        if not tool:
            msg = f"Tool '{name}' not found in registry."
            logger.error(msg, event="tool_not_found")
            return ToolResult.fail(msg)

        # Enforce security permissions if security manager is supplied
        if security_manager:
            try:
                security_manager.authorize(
                    action_name=f"tool:{tool.name}",
                    required_level=tool.required_permission,
                    context={"arguments": arguments},
                )
            except SecurityError as e:
                logger.warning(f"Execution of '{tool.name}' blocked by security: {e}", event="tool_security_denied")
                return ToolResult.fail(f"Security authorization failed: {str(e)}")

        # Execute tool safely
        return tool.run(arguments)
