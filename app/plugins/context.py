"""Sandboxed PluginContext exposing approved capabilities to plugins."""

from typing import Any, Callable, Optional
from app.logging import get_logger
from app.plugins.config import PluginConfigManager, PluginSecretManager
from app.plugins.events import EventBus
from app.plugins.manifest import PluginManifest
from app.plugins.models import PluginCapability, PluginHealth, PluginHealthStatus
from app.plugins.permissions import PluginPermissionError, PluginPermissionManager
from app.plugins.tool_wrapper import PluginToolWrapper
from app.tools.base import BaseTool
from app.tools.registry import ToolRegistry

logger = get_logger("plugins.context")


class PluginContext:
    """Sandboxed execution context passed to plugins, providing capability-gated services."""

    def __init__(
        self,
        manifest: PluginManifest,
        tool_registry: ToolRegistry,
        event_bus: EventBus,
        config_manager: PluginConfigManager,
        secret_manager: PluginSecretManager,
        permission_manager: PluginPermissionManager,
        notification_service: Optional[Any] = None,
        audit_repo: Optional[Any] = None,
    ):
        self.manifest = manifest
        self._tool_registry = tool_registry
        self._event_bus = event_bus
        self._config_manager = config_manager
        self._secret_manager = secret_manager
        self._permission_manager = permission_manager
        self._notification_service = notification_service
        self._audit_repo = audit_repo

        self.plugin_id = manifest.id
        self.health = PluginHealth()
        self.registered_tools: list[str] = []
        self.subscribed_events: list[str] = []

    def register_tool(self, tool: BaseTool) -> bool:
        """Register a tool into ToolRegistry with strict permission validation."""
        try:
            # 1. Enforce that tool permissions do not exceed declared manifest limits
            self._permission_manager.validate_tool_registration(self.manifest, tool.required_permission)

            # 2. Wrap tool with ownership tracking and exception barrier
            wrapper = PluginToolWrapper(inner_tool=tool, plugin_id=self.plugin_id)

            # 3. Register in central ToolRegistry
            self._tool_registry.register(wrapper)
            self.registered_tools.append(wrapper.name)

            logger.info(
                f"Plugin '{self.plugin_id}' registered tool '{wrapper.name}' [{wrapper.required_permission.name}]",
                event="plugin_tool_registered",
            )
            self._log_audit("plugin_tool_registered", {"tool": wrapper.name, "permission": wrapper.required_permission.name})
            return True
        except PluginPermissionError as pe:
            logger.error(f"Permission denied registering tool '{tool.name}': {pe}", event="plugin_permission_denied")
            self.health.mark_error(str(pe))
            self._log_audit("plugin_tool_denied", {"tool": tool.name, "error": str(pe)})
            raise
        except Exception as e:
            logger.error(f"Failed registering tool '{tool.name}': {e}", event="plugin_tool_register_failed")
            self.health.mark_error(str(e))
            return False

    def subscribe_event(self, event_name: str, handler: Callable[[dict[str, Any]], None]) -> bool:
        """Subscribe to an approved event with payload sanitization."""
        try:
            self._event_bus.subscribe(event_name=event_name, plugin_id=self.plugin_id, handler=handler)
            self.subscribed_events.append(event_name)
            return True
        except Exception as e:
            logger.error(f"Failed subscribing to event '{event_name}': {e}", event="plugin_event_sub_failed")
            return False

    def emit_event(self, event_name: str, payload: Optional[dict[str, Any]] = None) -> int:
        """Emit an event onto the system event bus."""
        return self._event_bus.emit(event_name=event_name, payload=payload, source_plugin=self.plugin_id)

    def get_config(self, key: str, default: Any = None) -> Any:
        """Retrieve isolated configuration for this plugin."""
        return self._config_manager.get_plugin_config(self.plugin_id, key, default)

    def set_config(self, key: str, value: Any) -> None:
        """Store isolated configuration for this plugin."""
        self._config_manager.set_plugin_config(self.plugin_id, key, value)

    def get_secret(self, secret_key: str) -> Optional[str]:
        """Retrieve isolated secret for this plugin. Cannot read another plugin's secrets."""
        return self._secret_manager.get_secret(
            requesting_plugin_id=self.plugin_id,
            target_plugin_id=self.plugin_id,
            secret_key=secret_key,
        )

    def set_secret(self, secret_key: str, secret_value: str) -> None:
        """Store isolated secret for this plugin."""
        self._secret_manager.set_secret(self.plugin_id, secret_key, secret_value)

    def send_notification(self, title: str, message: str) -> bool:
        """Send a desktop/voice notification if 'notifications.send' capability is granted."""
        if not self._permission_manager.check_capability(self.manifest, PluginCapability.NOTIFICATIONS_SEND.value):
            logger.warning(
                f"Plugin '{self.plugin_id}' attempted to send notification without declared capability",
                event="plugin_capability_denied",
            )
            return False

        if self._notification_service:
            try:
                self._notification_service.send_notification(title=title, message=message, channel="desktop")
                return True
            except Exception as e:
                logger.error(f"Failed sending notification: {e}", event="plugin_notification_failed")
                return False
        return False

    def report_health(self, status: PluginHealthStatus, details: Optional[str] = None) -> None:
        """Update plugin health status."""
        self.health.status = status
        if details:
            self.health.last_error = details

    def log_info(self, message: str) -> None:
        logger.info(f"[{self.plugin_id}] {message}", event="plugin_log_info")

    def log_warning(self, message: str) -> None:
        logger.warning(f"[{self.plugin_id}] {message}", event="plugin_log_warning")

    def log_error(self, message: str) -> None:
        logger.error(f"[{self.plugin_id}] {message}", event="plugin_log_error")

    def _log_audit(self, action: str, details: dict[str, Any]) -> None:
        if self._audit_repo:
            try:
                self._audit_repo.log_event(
                    action=f"plugin:{self.plugin_id}:{action}",
                    user="plugin_subsystem",
                    status="SUCCESS",
                    details=details,
                )
            except Exception as ex:
                logger.debug(f"Audit log failed: {ex}")
