"""Domain models and lifecycle enumerations for the JARVIS Plugin Subsystem."""

from datetime import datetime, timezone
from enum import Enum
from typing import Any, Optional
from pydantic import BaseModel, Field


class PluginLifecycleState(str, Enum):
    """Predictable lifecycle states for a JARVIS plugin."""
    DISCOVERED = "DISCOVERED"
    VALIDATING = "VALIDATING"
    VALIDATED = "VALIDATED"
    LOADING = "LOADING"
    LOADED = "LOADED"
    INITIALIZING = "INITIALIZING"
    INITIALIZED = "INITIALIZED"
    REGISTERING = "REGISTERING"
    ENABLED = "ENABLED"
    RUNNING = "RUNNING"
    DISABLING = "DISABLING"
    DISABLED = "DISABLED"
    FAILED = "FAILED"
    SHUTTING_DOWN = "SHUTTING_DOWN"
    SHUTDOWN = "SHUTDOWN"

    @property
    def is_active(self) -> bool:
        return self in (PluginLifecycleState.ENABLED, PluginLifecycleState.RUNNING)


class PluginHealthStatus(str, Enum):
    """Operational health grading for a plugin."""
    HEALTHY = "HEALTHY"
    DEGRADED = "DEGRADED"
    UNHEALTHY = "UNHEALTHY"
    UNKNOWN = "UNKNOWN"


class PluginHealth(BaseModel):
    """Health status and telemetry metrics for a loaded plugin."""
    status: PluginHealthStatus = Field(default=PluginHealthStatus.UNKNOWN)
    last_error: Optional[str] = Field(default=None)
    error_count: int = Field(default=0)
    last_updated_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    metrics: dict[str, Any] = Field(default_factory=dict)

    def mark_healthy(self) -> None:
        self.status = PluginHealthStatus.HEALTHY
        self.last_updated_at = datetime.now(timezone.utc).isoformat()

    def mark_error(self, error: str) -> None:
        self.last_error = error
        self.error_count += 1
        self.status = PluginHealthStatus.DEGRADED if self.error_count < 3 else PluginHealthStatus.UNHEALTHY
        self.last_updated_at = datetime.now(timezone.utc).isoformat()


class PluginCapability(str, Enum):
    """Standardized capability declarations for plugins and skills."""
    SYSTEM_INFO = "system.info"
    FILESYSTEM_READ = "filesystem.read"
    FILESYSTEM_WRITE = "filesystem.write"
    NETWORK_REQUEST = "network.request"
    BROWSER_ACCESS = "browser.access"
    NOTIFICATIONS_SEND = "notifications.send"
    MEDIA_CONTROL = "media.control"
    CALENDAR_READ = "calendar.read"
    CALENDAR_WRITE = "calendar.write"
    EMAIL_READ = "email.read"
    EMAIL_WRITE = "email.send"
    CHAT_MESSAGE = "chat.send"
    SMART_HOME = "smarthome.control"
    GAME_SERVER = "gameserver.control"


class PluginInfo(BaseModel):
    """Public summary representation of a plugin for UI and AI introspection."""
    id: str
    name: str
    version: str
    description: str
    author: str
    state: PluginLifecycleState
    health: PluginHealthStatus
    tools: list[str] = Field(default_factory=list)
    capabilities: list[str] = Field(default_factory=list)
    permissions: list[str] = Field(default_factory=list)
    event_subscriptions: list[str] = Field(default_factory=list)
    last_error: Optional[str] = None
