"""Sample Plugin: System Summary Skill."""

import os
import platform
import sys
from typing import Any, Optional, Type
from pydantic import BaseModel, Field

from app.plugins.context import PluginContext
from app.plugins.sdk import BasePlugin
from app.security.permissions import PermissionLevel
from app.tools.base import BaseTool, ToolResult


class GetSystemSummaryInput(BaseModel):
    include_disk: Optional[bool] = Field(default=True, description="Whether to include disk storage metrics")


class GetSystemSummaryTool(BaseTool):
    """Tool exposing consolidated system summary metrics."""

    def __init__(self, plugin: "SystemSummaryPlugin"):
        self.plugin = plugin

    @property
    def name(self) -> str:
        return "get_system_summary"

    @property
    def description(self) -> str:
        return "Get a clean summary of system hardware, OS version, Python runtime, and resource utilization."

    @property
    def required_permission(self) -> PermissionLevel:
        return PermissionLevel.READ

    @property
    def input_schema(self) -> Type[BaseModel]:
        return GetSystemSummaryInput

    def execute(self, params: BaseModel) -> ToolResult:
        try:
            p_args = params.model_dump() if hasattr(params, "model_dump") else {}
            include_disk = p_args.get("include_disk", True)

            # Gather platform details safely
            os_name = f"{platform.system()} {platform.release()}"
            arch = platform.machine()
            cpu_name = platform.processor() or "Multi-Core CPU"
            py_ver = f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}"

            lines = [
                "=== System Resource Summary ===",
                f"• OS: {os_name} ({arch})",
                f"• Processor: {cpu_name}",
                f"• Python Runtime: {py_ver}",
                f"• System Architecture: {platform.architecture()[0]}",
            ]

            data = {
                "os": os_name,
                "architecture": arch,
                "processor": cpu_name,
                "python_version": py_ver,
            }

            try:
                import psutil
                mem = psutil.virtual_memory()
                lines.append(f"• RAM: {mem.used / (1024**3):.1f} GB used / {mem.total / (1024**3):.1f} GB total ({mem.percent}%)")
                lines.append(f"• CPU Utilization: {psutil.cpu_percent(interval=None)}%")
                data["ram_percent"] = mem.percent
                data["cpu_percent"] = psutil.cpu_percent(interval=None)

                if include_disk:
                    disk = psutil.disk_usage(os.path.abspath(os.sep))
                    lines.append(f"• Primary Disk: {disk.free / (1024**3):.1f} GB free of {disk.total / (1024**3):.1f} GB ({disk.percent}% used)")
                    data["disk_free_gb"] = round(disk.free / (1024**3), 1)
            except Exception:
                lines.append("• Telemetry: Detailed psutil metrics unavailable")

            return ToolResult.ok(
                data=data,
                message="\n".join(lines),
            )
        except Exception as e:
            return ToolResult.fail(f"Failed to compile system summary: {str(e)}")


class SystemSummaryPlugin(BasePlugin):
    """Safe, read-only diagnostic skill providing hardware and OS utilization summaries."""

    def initialize(self, context: PluginContext) -> bool:
        context.log_info("Initializing SystemSummaryPlugin...")

        # Register safe read-only tool
        tool = GetSystemSummaryTool(self)
        context.register_tool(tool)

        # Subscribe to approved user command events
        context.subscribe_event("USER_COMMAND", self._on_user_command)
        return True

    def on_enable(self) -> None:
        self.context.log_info("SystemSummaryPlugin enabled and active.")

    def on_disable(self) -> None:
        self.context.log_info("SystemSummaryPlugin disabled.")

    def shutdown(self) -> None:
        self.context.log_info("SystemSummaryPlugin shutting down.")

    def _on_user_command(self, payload: dict[str, Any]) -> None:
        # Example harmless event reaction
        cmd = payload.get("command", "")
        if "summary" in str(cmd).lower():
            self.context.log_info(f"SystemSummaryPlugin detected relevant user command: {cmd}")
