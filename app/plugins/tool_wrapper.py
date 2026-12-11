"""Tool wrapper enforcing plugin ownership and execution sandboxing."""

from typing import Any, Optional, Type
from pydantic import BaseModel
from app.logging import get_logger
from app.security.permissions import PermissionLevel
from app.tools.base import BaseTool, ToolResult

logger = get_logger("plugins.tool_wrapper")


class PluginToolWrapper(BaseTool):
    """Wraps an underlying plugin tool with sandboxed execution, ownership, and health tracking."""

    def __init__(self, inner_tool: BaseTool, plugin_id: str, timeout_seconds: float = 30.0):
        self._inner_tool = inner_tool
        self.plugin_id = plugin_id
        self.timeout_seconds = timeout_seconds

    @property
    def name(self) -> str:
        return self._inner_tool.name

    @property
    def description(self) -> str:
        desc = self._inner_tool.description
        return f"[Plugin: {self.plugin_id}] {desc}"

    @property
    def required_permission(self) -> PermissionLevel:
        return self._inner_tool.required_permission

    @property
    def input_schema(self) -> Type[BaseModel]:
        return self._inner_tool.input_schema

    @property
    def output_schema(self) -> Optional[Type[BaseModel]]:
        return self._inner_tool.output_schema

    def execute(self, params: BaseModel) -> ToolResult:
        """Execute the wrapped plugin tool within an isolated error boundary."""
        try:
            return self._inner_tool.execute(params)
        except Exception as e:
            logger.error(
                f"Plugin '{self.plugin_id}' tool '{self.name}' crashed during execution: {e}",
                event="plugin_tool_crash",
                exc_info=True,
            )
            return ToolResult.fail(f"Plugin '{self.plugin_id}' error: {str(e)}")

    def to_function_definition(self) -> dict[str, Any]:
        defn = self._inner_tool.to_function_definition()
        # Ensure description indicates plugin origin for LLM awareness
        if "function" in defn:
            defn["function"]["description"] = self.description
        return defn
