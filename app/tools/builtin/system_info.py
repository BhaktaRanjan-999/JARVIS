"""Built-in tool for querying safe system and OS metadata."""

import platform
import sys
from typing import Optional
from pydantic import BaseModel, Field

from app.security.permissions import PermissionLevel
from app.tools.base import BaseTool, ToolResult


class SystemInfoInput(BaseModel):
    """Input parameters for SystemInfoTool."""
    include_python: bool = Field(default=True, description="Include Python version details")


class SystemInfoTool(BaseTool):
    """Queries safe system information including OS version, machine architecture, and Python runtime."""

    @property
    def name(self) -> str:
        return "system_info"

    @property
    def description(self) -> str:
        return "Returns safe, read-only system information about the host Windows environment and hardware architecture."

    @property
    def required_permission(self) -> PermissionLevel:
        return PermissionLevel.READ

    @property
    def input_schema(self) -> type[BaseModel]:
        return SystemInfoInput

    def execute(self, params: SystemInfoInput) -> ToolResult:
        data = {
            "os": platform.system(),
            "os_release": platform.release(),
            "os_version": platform.version(),
            "architecture": platform.machine(),
            "processor": platform.processor(),
        }
        if params.include_python:
            data["python_version"] = sys.version
            data["python_executable"] = sys.executable

        return ToolResult.ok(data=data)
