"""Base tool specification, execution result, and interface definitions."""

from abc import ABC, abstractmethod
from typing import Any, Optional, Type
from pydantic import BaseModel, Field, ValidationError

from app.logging import get_logger
from app.security.permissions import PermissionLevel

logger = get_logger("tools.base")


class ToolResult(BaseModel):
    """Standardized result returned by any tool execution."""
    success: bool
    data: Any = None
    error: Optional[str] = None
    metadata: dict[str, Any] = Field(default_factory=dict)

    @property
    def message(self) -> Optional[str]:
        return self.metadata.get("message")

    @property
    def output(self) -> str:
        if isinstance(self.data, str):
            return self.data
        return self.message or str(self.data or "")

    @classmethod
    def ok(cls, data: Any = None, **metadata: Any) -> "ToolResult":
        return cls(success=True, data=data, metadata=metadata)

    @classmethod
    def fail(cls, error: str, **metadata: Any) -> "ToolResult":
        return cls(success=False, error=error, metadata=metadata)


class BaseTool(ABC):
    """Abstract base class that all JARVIS tools and skills must implement.

    Enforces strongly-typed input validation via Pydantic, explicit permission tiers,
    safe error boundary handling, and AI-ready JSON schema exporting.
    """

    @property
    @abstractmethod
    def name(self) -> str:
        """Unique identifier name for the tool."""
        pass

    @property
    @abstractmethod
    def description(self) -> str:
        """Human and LLM readable explanation of what the tool accomplishes."""
        pass

    @property
    @abstractmethod
    def required_permission(self) -> PermissionLevel:
        """The minimum permission tier required to invoke this tool."""
        pass

    @property
    @abstractmethod
    def input_schema(self) -> Type[BaseModel]:
        """Pydantic model validating input arguments."""
        pass

    @property
    def output_schema(self) -> Optional[Type[BaseModel]]:
        """Optional Pydantic model defining return shape."""
        return None

    @abstractmethod
    def execute(self, params: BaseModel) -> ToolResult:
        """Execute tool logic using validated input parameters."""
        pass

    def run(self, raw_input: dict[str, Any]) -> ToolResult:
        """Validate raw input arguments and execute within a safe error boundary."""
        try:
            validated_params = self.input_schema.model_validate(raw_input)
        except ValidationError as e:
            msg = f"Validation failed for tool '{self.name}': {e}"
            logger.warning(msg, event="validation_error")
            return ToolResult.fail(msg)

        try:
            result = self.execute(validated_params)
            return result
        except Exception as e:
            msg = f"Error executing tool '{self.name}': {str(e)}"
            logger.error(msg, event="tool_execution_error", exc_info=True)
            return ToolResult.fail(msg)

    def to_function_definition(self) -> dict[str, Any]:
        """Generate provider-agnostic function declaration compatible with LLM tool calling."""
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": self.input_schema.model_json_schema(),
            },
        }
