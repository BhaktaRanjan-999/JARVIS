"""Built-in tool for querying comprehensive Windows system, hardware, and OS metrics."""

import getpass
import os
import platform
import socket
import sys
from typing import Any, Optional, Type
import psutil
from pydantic import BaseModel, Field

from app.logging import get_logger
from app.security.permissions import PermissionLevel
from app.tools.base import BaseTool, ToolResult

logger = get_logger("tools.system_info")


class SystemInfoInput(BaseModel):
    """Input parameters for SystemInfoTool."""
    category: Optional[str] = Field(
        default="all",
        description="Filter metrics: 'all' | 'cpu' | 'memory' | 'ram' | 'disk' | 'os' | 'hostname' | 'battery' | 'network' | 'uptime' | 'processes'",
    )
    include_python: bool = Field(default=True, description="Include Python runtime details")


class SystemInfoTool(BaseTool):
    """Queries comprehensive read-only system metrics: CPU, RAM, Disk, OS, Hostname, Battery, Network."""

    @property
    def name(self) -> str:
        return "system_info"

    @property
    def description(self) -> str:
        return "Returns safe, read-only system metrics including CPU usage, RAM, Disk, OS version, Hostname, Battery, and Network status."

    @property
    def required_permission(self) -> PermissionLevel:
        return PermissionLevel.READ

    @property
    def input_schema(self) -> Type[BaseModel]:
        return SystemInfoInput

    def execute(self, params: SystemInfoInput) -> ToolResult:
        category = (params.category or "all").lower().strip()
        data: dict[str, Any] = {}

        # 1. OS & Architecture Details
        if category in ("all", "os"):
            data.update({
                "os": platform.system(),
                "os_release": platform.release(),
                "os_version": platform.version(),
                "architecture": platform.machine(),
                "processor": platform.processor(),
            })

        # 2. Hostname & User
        if category in ("all", "hostname", "user"):
            try:
                data["hostname"] = platform.node() or socket.gethostname()
                data["username"] = getpass.getuser()
            except Exception as e:
                data["hostname"] = "localhost"
                logger.debug(f"Could not retrieve hostname/user: {e}")

        # 3. CPU Usage
        if category in ("all", "cpu"):
            try:
                cpu_freq = psutil.cpu_freq()
                data["cpu"] = {
                    "usage_percent": psutil.cpu_percent(interval=0.05),
                    "logical_cores": psutil.cpu_count(logical=True),
                    "physical_cores": psutil.cpu_count(logical=False),
                    "frequency_mhz": round(cpu_freq.current, 1) if cpu_freq else None,
                }
            except Exception as e:
                data["cpu"] = {"error": str(e)}

        # 4. RAM Usage
        if category in ("all", "memory", "ram"):
            try:
                mem = psutil.virtual_memory()
                data["memory"] = {
                    "total_mb": round(mem.total / (1024 * 1024), 1),
                    "available_mb": round(mem.available / (1024 * 1024), 1),
                    "used_mb": round(mem.used / (1024 * 1024), 1),
                    "percent_used": mem.percent,
                }
            except Exception as e:
                data["memory"] = {"error": str(e)}

        # 5. Disk Usage
        if category in ("all", "disk", "storage"):
            try:
                system_drive = os.path.splitdrive(sys.executable)[0] or "C:"
                disk = psutil.disk_usage(f"{system_drive}\\")
                data["disk"] = {
                    "drive": system_drive,
                    "total_gb": round(disk.total / (1024 ** 3), 2),
                    "used_gb": round(disk.used / (1024 ** 3), 2),
                    "free_gb": round(disk.free / (1024 ** 3), 2),
                    "percent_used": disk.percent,
                }
            except Exception as e:
                data["disk"] = {"error": str(e)}

        # 6. Battery Status
        if category in ("all", "battery", "power"):
            try:
                battery = psutil.sensors_battery()
                if battery:
                    data["battery"] = {
                        "has_battery": True,
                        "percent": round(battery.percent, 1),
                        "power_plugged": battery.power_plugged,
                        "secs_left": battery.secsleft if battery.secsleft > 0 else "Charging/Unknown",
                    }
                else:
                    data["battery"] = {
                        "has_battery": False,
                        "power_plugged": True,
                        "status": "Running on AC power (desktop or non-battery hardware)",
                    }
            except Exception as e:
                data["battery"] = {"has_battery": False, "error": str(e)}

        # 7. Network Status
        if category in ("all", "network", "net"):
            try:
                net_io = psutil.net_io_counters()
                # Determine default outgoing IP
                ip_addr = "127.0.0.1"
                try:
                    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
                        s.connect(("8.8.8.8", 80))
                        ip_addr = s.getsockname()[0]
                except Exception:
                    pass

                data["network"] = {
                    "is_connected": ip_addr != "127.0.0.1",
                    "local_ip": ip_addr,
                    "bytes_sent_mb": round(net_io.bytes_sent / (1024 * 1024), 2),
                    "bytes_recv_mb": round(net_io.bytes_recv / (1024 * 1024), 2),
                }
            except Exception as e:
                data["network"] = {"error": str(e)}

        # 8. System Uptime
        if category in ("all", "uptime", "boot"):
            try:
                import time
                boot_time = psutil.boot_time()
                uptime_sec = max(0.0, time.time() - boot_time)
                hours, remainder = divmod(int(uptime_sec), 3600)
                minutes, seconds = divmod(remainder, 60)
                data["uptime"] = {
                    "uptime_seconds": round(uptime_sec, 1),
                    "boot_timestamp": boot_time,
                    "formatted": f"{hours}h {minutes}m {seconds}s",
                }
            except Exception as e:
                data["uptime"] = {"error": str(e)}

        # 9. Active Process Count
        if category in ("all", "processes", "tasks"):
            try:
                data["processes"] = {
                    "active_count": len(psutil.pids()),
                }
            except Exception as e:
                data["processes"] = {"error": str(e)}

        # Always include backwards-compatible fields for existing tests
        if "os" not in data:
            data["os"] = platform.system()
        if params.include_python:
            data["python_version"] = sys.version
            data["python_executable"] = sys.executable

        return ToolResult.ok(data=data)
