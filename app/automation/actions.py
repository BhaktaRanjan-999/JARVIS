from __future__ import annotations

from typing import TYPE_CHECKING, Any, Optional

from app.logging import get_logger
from app.notifications.models import NotificationChannel, NotificationLevel
from app.notifications.service import NotificationService

if TYPE_CHECKING:
    from app.security.policy import SecurityManager
    from app.tools.registry import ToolRegistry

logger = get_logger("automation.actions")


class ActionDispatcher:
    """Dispatches automation actions safely through SecurityManager and ToolRegistry."""

    def __init__(
        self,
        tool_registry: ToolRegistry,
        security_manager: Optional[SecurityManager] = None,
        notification_service: Optional[NotificationService] = None,
    ):
        self.tool_registry = tool_registry
        self.security_manager = security_manager
        self.notification_service = notification_service

    def set_notification_service(self, service: NotificationService) -> None:
        self.notification_service = service

    def execute_action(self, action_config: dict[str, Any]) -> dict[str, Any]:
        """Execute an action definition with security policy checks."""
        action_type = action_config.get("type", "notification").lower()

        if action_type == "notification":
            return self._execute_notification(action_config)
        elif action_type == "voice":
            return self._execute_voice(action_config)
        elif action_type == "tool":
            return self._execute_tool(action_config)
        elif action_type == "open_url":
            return self._execute_url(action_config)
        elif action_type == "launch_app":
            return self._execute_launch_app(action_config)
        else:
            raise ValueError(f"Unsupported automation action type: '{action_type}'")

    def _execute_notification(self, config: dict[str, Any]) -> dict[str, Any]:
        title = config.get("title", "Automation Alert")
        message = config.get("message", "")
        level = config.get("level", "info")
        channel = config.get("channel", "desktop")

        if self.notification_service:
            item = self.notification_service.notify(
                title=title,
                message=message,
                level=NotificationLevel(level),
                channel=NotificationChannel(channel),
                metadata=config.get("metadata", {}),
            )
            return {"status": "success", "notification_id": item.id}

        logger.info(f"[Fallback Notification] {title}: {message}")
        return {"status": "success", "fallback": True}

    def _execute_voice(self, config: dict[str, Any]) -> dict[str, Any]:
        message = config.get("message", "")
        title = config.get("title", "Announcement")
        if self.notification_service:
            item = self.notification_service.notify(
                title=title,
                message=message,
                level=NotificationLevel.INFO,
                channel=NotificationChannel.VOICE,
            )
            return {"status": "success", "notification_id": item.id}
        return {"status": "success", "spoken": message}

    def _execute_tool(self, config: dict[str, Any]) -> dict[str, Any]:
        tool_name = config.get("tool_name")
        params = config.get("parameters", {})
        if not tool_name:
            raise ValueError("Tool action requires 'tool_name'")

        tool = self.tool_registry.get(tool_name)
        if not tool:
            raise ValueError(f"Tool '{tool_name}' not found in Tool Registry")

        # Safe execution through tool registry enforcing SecurityManager policies
        result = self.tool_registry.execute_tool(tool_name, arguments=params, security_manager=self.security_manager)
        status = "success" if result.success else "denied" if "authorization" in (result.error or "").lower() else "error"
        return {
            "status": status,
            "output": result.data,
            "error": result.error,
        }

    def _execute_url(self, config: dict[str, Any]) -> dict[str, Any]:
        url = config.get("url")
        if not url:
            raise ValueError("URL action requires 'url'")
        return self._execute_tool({
            "tool_name": "open_website",
            "parameters": {"url": url},
        })

    def _execute_launch_app(self, config: dict[str, Any]) -> dict[str, Any]:
        app_name = config.get("app_name")
        if not app_name:
            raise ValueError("launch_app action requires 'app_name'")
        return self._execute_tool({
            "tool_name": "launch_app",
            "parameters": {"app_name": app_name},
        })
