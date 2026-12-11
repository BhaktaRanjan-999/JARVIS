"""Windows OS integration and system control subsystem."""

from app.system.app_discovery import DiscoveredApp, WindowsAppDiscovery
from app.system.startup import WindowsStartupManager

__all__ = ["DiscoveredApp", "WindowsAppDiscovery", "WindowsStartupManager"]

