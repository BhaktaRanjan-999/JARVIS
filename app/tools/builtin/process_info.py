"""Controlled Windows process inspection and resource telemetry tool.

Provides safe, read-only inspection of running processes, identifying top CPU
and memory consumers without permitting arbitrary or destructive process manipulation.
"""

from datetime import datetime
from typing import Any, Optional, Type
import psutil
from pydantic import BaseModel, Field

from app.logging import get_logger
from app.security.permissions import PermissionLevel
from app.tools.base import BaseTool, ToolResult

logger = get_logger("tools.process_info")


class ProcessInfoInput(BaseModel):
    """Input parameters for ProcessInfoTool."""
    action: str = Field(
        default="top_memory",
        description="Inspection action: 'top_memory' | 'top_cpu' | 'list' | 'find'",
    )
    limit: int = Field(
        default=10,
        ge=1,
        le=50,
        description="Maximum number of process entries to return.",
    )
    filter_name: Optional[str] = Field(
        default=None,
        description="Optional process name substring to filter by (e.g. 'chrome', 'python').",
    )


class ProcessInfoTool(BaseTool):
    """Controlled read-only process inspection tool.
    
    Identifies active processes, memory hogs, and CPU-intensive applications.
    Strictly forbids process termination.
    """

    @property
    def name(self) -> str:
        return "process_info"

    @property
    def description(self) -> str:
        return (
            "Safely inspect running processes and identify top RAM or CPU consumers "
            "(e.g. 'What is using my RAM?', 'What's using my CPU?'). Read-only."
        )

    @property
    def required_permission(self) -> PermissionLevel:
        return PermissionLevel.READ

    @property
    def input_schema(self) -> Type[BaseModel]:
        return ProcessInfoInput

    def execute(self, params: ProcessInfoInput) -> ToolResult:
        action = params.action.lower().strip()
        limit = params.limit
        filter_name = (params.filter_name or "").lower().strip()

        logger.info(
            f"Inspecting processes with action='{action}', limit={limit}, filter='{filter_name}'",
            event="process_inspection_started",
        )

        processes: list[dict[str, Any]] = []

        try:
            # Enumerate processes with selected safe attributes
            for proc in psutil.process_iter(["pid", "name", "cpu_percent", "memory_percent", "memory_info", "status"]):
                try:
                    info = proc.info
                    name = info.get("name") or "unknown"
                    if filter_name and filter_name not in name.lower():
                        continue

                    mem_info = info.get("memory_info")
                    mem_rss_mb = round(mem_info.rss / (1024 * 1024), 1) if mem_info else 0.0
                    mem_percent = round(info.get("memory_percent") or 0.0, 2)
                    cpu_percent = round(info.get("cpu_percent") or 0.0, 1)

                    processes.append({
                        "pid": info.get("pid"),
                        "name": name,
                        "cpu_percent": cpu_percent,
                        "memory_percent": mem_percent,
                        "memory_mb": mem_rss_mb,
                        "status": info.get("status"),
                    })
                except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
                    continue

        except Exception as e:
            logger.error(f"Failed enumerating processes: {e}", event="process_enum_error")
            return ToolResult.fail(f"Could not retrieve process list: {e}")

        # Sort according to requested action
        if action in ("top_memory", "ram", "memory"):
            processes.sort(key=lambda p: p["memory_mb"], reverse=True)
            headline = f"Top {min(limit, len(processes))} memory-consuming processes:"
        elif action in ("top_cpu", "cpu"):
            processes.sort(key=lambda p: p["cpu_percent"], reverse=True)
            headline = f"Top {min(limit, len(processes))} CPU-consuming processes:"
        elif action == "find":
            headline = f"Found {len(processes)} processes matching '{filter_name}':"
        else:
            # Default list sorted by PID
            processes.sort(key=lambda p: p["pid"] or 0)
            headline = f"Listing {min(limit, len(processes))} running processes:"

        selected = processes[:limit]

        return ToolResult.ok(
            data={
                "action": action,
                "total_scanned": len(processes),
                "count": len(selected),
                "processes": selected,
                "timestamp": datetime.now().isoformat(),
            },
            message=headline,
        )
