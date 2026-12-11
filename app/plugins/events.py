"""Central, thread-safe EventBus and event definitions for JARVIS plugins and integrations."""

from enum import Enum
import threading
from typing import Any, Callable, Optional
from app.logging import get_logger

logger = get_logger("plugins.events")


class ApprovedEvent(str, Enum):
    """Standardized event types that plugins may listen to or emit."""
    JARVIS_STARTED = "JARVIS_STARTED"
    JARVIS_STOPPING = "JARVIS_STOPPING"
    USER_COMMAND = "USER_COMMAND"
    TOOL_EXECUTED = "TOOL_EXECUTED"
    TASK_CREATED = "TASK_CREATED"
    TASK_COMPLETED = "TASK_COMPLETED"
    NOTIFICATION_CREATED = "NOTIFICATION_CREATED"
    APPLICATION_STARTED = "APPLICATION_STARTED"
    APPLICATION_CLOSED = "APPLICATION_CLOSED"
    BROWSER_OPENED = "BROWSER_OPENED"
    FILE_CREATED = "FILE_CREATED"
    VISION_ANALYSIS_COMPLETED = "VISION_ANALYSIS_COMPLETED"
    MEDIA_PLAYBACK_CHANGED = "MEDIA_PLAYBACK_CHANGED"
    PLUGIN_LOADED = "PLUGIN_LOADED"
    PLUGIN_ENABLED = "PLUGIN_ENABLED"
    PLUGIN_DISABLED = "PLUGIN_DISABLED"


class EventBus:
    """Thread-safe publish/subscribe event manager with payload scrubbing and fault isolation."""

    def __init__(self):
        self._lock = threading.RLock()
        # event_name -> list of (plugin_id, handler_func)
        self._subscribers: dict[str, list[tuple[str, Callable[[dict[str, Any]], None]]]] = {}

    def subscribe(self, event_name: str, plugin_id: str, handler: Callable[[dict[str, Any]], None]) -> None:
        """Register an event listener for a given plugin."""
        with self._lock:
            listeners = self._subscribers.setdefault(event_name, [])
            listeners.append((plugin_id, handler))
            logger.debug(f"Plugin '{plugin_id}' subscribed to event '{event_name}'", event="event_subscribed")

    def unsubscribe_all(self, plugin_id: str) -> None:
        """Remove all listeners registered by a specific plugin (called on disable/shutdown)."""
        with self._lock:
            for event_name, listeners in list(self._subscribers.items()):
                self._subscribers[event_name] = [
                    (p_id, fn) for (p_id, fn) in listeners if p_id != plugin_id
                ]

    def emit(self, event_name: str, payload: Optional[dict[str, Any]] = None, source_plugin: Optional[str] = None) -> int:
        """Emit an event, deliver sanitized payload to all subscribers, and isolate errors."""
        safe_payload = self._sanitize_payload(payload or {})
        delivered_count = 0

        with self._lock:
            listeners = list(self._subscribers.get(event_name, []))

        for plugin_id, handler in listeners:
            try:
                handler(safe_payload)
                delivered_count += 1
            except Exception as e:
                logger.error(
                    f"Exception in event handler for plugin '{plugin_id}' on event '{event_name}': {e}",
                    event="event_handler_failed",
                    exc_info=True,
                )

        return delivered_count

    def _sanitize_payload(self, payload: dict[str, Any]) -> dict[str, Any]:
        """Strip sensitive credentials, authorization tokens, and secrets from event payloads."""
        sanitized = {}
        sensitive_keys = {"token", "secret", "password", "key", "authorization", "auth", "api_key", "cookie"}

        for k, v in payload.items():
            if any(s in k.lower() for s in sensitive_keys):
                sanitized[k] = "[REDACTED]"
            elif isinstance(v, dict):
                sanitized[k] = self._sanitize_payload(v)
            else:
                sanitized[k] = v

        return sanitized
