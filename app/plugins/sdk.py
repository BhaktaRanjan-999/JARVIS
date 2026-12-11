"""Developer-facing Plugin SDK for JARVIS extensibility."""

from abc import ABC, abstractmethod
from typing import Optional
from app.plugins.context import PluginContext
from app.plugins.manifest import PluginManifest
from app.plugins.models import PluginHealth


class BasePlugin(ABC):
    """Abstract base class that all JARVIS external plugins and skills must implement."""

    def __init__(self):
        self._context: Optional[PluginContext] = None

    @property
    def context(self) -> PluginContext:
        if self._context is None:
            raise RuntimeError("Plugin has not been initialized with a PluginContext.")
        return self._context

    @property
    def manifest(self) -> PluginManifest:
        return self.context.manifest

    @property
    def plugin_id(self) -> str:
        return self.manifest.id

    def bind_context(self, context: PluginContext) -> None:
        """Bind execution context before initialize is called."""
        self._context = context

    @abstractmethod
    def initialize(self, context: PluginContext) -> bool:
        """Initialize plugin state, register tools, and subscribe to events."""
        pass

    def on_enable(self) -> None:
        """Called immediately after the plugin is enabled."""
        pass

    def on_disable(self) -> None:
        """Called when the plugin is disabled or prior to shutdown."""
        pass

    def shutdown(self) -> None:
        """Clean up active background threads, connections, or resources."""
        pass

    def get_health(self) -> PluginHealth:
        """Return operational health status."""
        if self._context:
            return self._context.health
        return PluginHealth()
