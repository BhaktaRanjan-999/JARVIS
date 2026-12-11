"""Built-in desktop application launching tool module.

Maintains backward-compatibility by importing from app_launcher.
"""

from app.tools.builtin.app_launcher import (
    ControlledAppRegistry,
    LaunchAppInput,
    LaunchAppTool,
    ListInstalledAppsInput,
    ListInstalledAppsTool,
)

__all__ = [
    "ControlledAppRegistry",
    "LaunchAppInput",
    "LaunchAppTool",
    "ListInstalledAppsInput",
    "ListInstalledAppsTool",
]

