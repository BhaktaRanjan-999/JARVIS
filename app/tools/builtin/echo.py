"""Built-in demonstration tool that echoes input text."""

from pydantic import BaseModel, Field
from app.security.permissions import PermissionLevel
from app.tools.base import BaseTool, ToolResult


class EchoInput(BaseModel):
    message: str = Field(..., description="Message string to echo back")
    repeat: int = Field(default=1, ge=1, le=10, description="Number of times to repeat the message")


class EchoTool(BaseTool):
    """Demonstration tool echoing input string for testing the tool pipeline."""

    @property
    def name(self) -> str:
        return "echo"

    @property
    def description(self) -> str:
        return "Echoes back the provided message for pipeline testing and verification."

    @property
    def required_permission(self) -> PermissionLevel:
        return PermissionLevel.SAFE_EXECUTE

    @property
    def input_schema(self) -> type[BaseModel]:
        return EchoInput

    def execute(self, params: EchoInput) -> ToolResult:
        repeated = " ".join([params.message] * params.repeat)
        return ToolResult.ok(data={"response": repeated})
