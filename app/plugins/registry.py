"""In-memory registry tracking discovered, loaded, and active plugins."""

from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional
from app.plugins.context import PluginContext
from app.plugins.manifest import PluginManifest
from app.plugins.models import PluginInfo, PluginLifecycleState
from app.plugins.sdk import BasePlugin


@dataclass
class PluginEntry:
    """Internal registry container for a managed plugin."""
    plugin_id: str
    directory: Path
    manifest: Optional[PluginManifest] = None
    instance: Optional[BasePlugin] = None
    context: Optional[PluginContext] = None
    state: PluginLifecycleState = PluginLifecycleState.DISCOVERED
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    def to_info(self) -> PluginInfo:
        tools = self.context.registered_tools if self.context else []
        events = self.context.subscribed_events if self.context else []
        health_status = self.context.health.status if self.context else "UNKNOWN"
        last_error = self.context.health.last_error if self.context else (self.errors[-1] if self.errors else None)

        return PluginInfo(
            id=self.plugin_id,
            name=self.manifest.name if self.manifest else self.plugin_id,
            version=self.manifest.version if self.manifest else "0.0.0",
            description=self.manifest.description if self.manifest else "",
            author=self.manifest.author if self.manifest else "Unknown",
            state=self.state,
            health=health_status,
            tools=tools,
            capabilities=self.manifest.capabilities if self.manifest else [],
            permissions=self.manifest.permissions if self.manifest else [],
            event_subscriptions=events,
            last_error=last_error,
        )


class PluginRegistry:
    """Registry maintaining current lifecycle states and active instances of plugins."""

    def __init__(self):
        self._entries: dict[str, PluginEntry] = {}

    def register_discovered(self, plugin_id: str, directory: Path) -> PluginEntry:
        """Register a newly discovered plugin entry."""
        entry = PluginEntry(plugin_id=plugin_id, directory=directory)
        self._entries[plugin_id] = entry
        return entry

    def get(self, plugin_id: str) -> Optional[PluginEntry]:
        return self._entries.get(plugin_id)

    def list_all(self) -> list[PluginEntry]:
        return list(self._entries.values())

    def list_active(self) -> list[PluginEntry]:
        return [e for e in self._entries.values() if e.state.is_active]

    def remove(self, plugin_id: str) -> bool:
        if plugin_id in self._entries:
            del self._entries[plugin_id]
            return True
        return False
