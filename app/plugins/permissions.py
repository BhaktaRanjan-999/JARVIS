"""Permission management and capability boundary enforcement for JARVIS plugins."""

from typing import Optional
from app.logging import get_logger
from app.plugins.manifest import PluginManifest
from app.plugins.models import PluginCapability
from app.security.permissions import PermissionLevel

logger = get_logger("plugins.permissions")


class PluginPermissionError(Exception):
    """Raised when a plugin attempts an action exceeding its declared permissions."""
    pass


# Capability to base required permission level mapping
CAPABILITY_PERMISSION_MAP: dict[str, PermissionLevel] = {
    PluginCapability.SYSTEM_INFO.value: PermissionLevel.READ,
    PluginCapability.FILESYSTEM_READ.value: PermissionLevel.READ,
    PluginCapability.FILESYSTEM_WRITE.value: PermissionLevel.CONFIRM_REQUIRED,
    PluginCapability.NETWORK_REQUEST.value: PermissionLevel.SAFE_EXECUTE,
    PluginCapability.BROWSER_ACCESS.value: PermissionLevel.SAFE_EXECUTE,
    PluginCapability.NOTIFICATIONS_SEND.value: PermissionLevel.SAFE_EXECUTE,
    PluginCapability.MEDIA_CONTROL.value: PermissionLevel.SAFE_EXECUTE,
    PluginCapability.CALENDAR_READ.value: PermissionLevel.READ,
    PluginCapability.CALENDAR_WRITE.value: PermissionLevel.CONFIRM_REQUIRED,
    PluginCapability.EMAIL_READ.value: PermissionLevel.READ,
    PluginCapability.EMAIL_WRITE.value: PermissionLevel.CONFIRM_REQUIRED,
    PluginCapability.CHAT_MESSAGE.value: PermissionLevel.CONFIRM_REQUIRED,
    PluginCapability.SMART_HOME.value: PermissionLevel.SAFE_EXECUTE,
    PluginCapability.GAME_SERVER.value: PermissionLevel.SAFE_EXECUTE,
}


class PluginPermissionManager:
    """Validates and enforces capability boundaries and tool permissions for plugins."""

    def __init__(self, enforce_strict: bool = True):
        self.enforce_strict = enforce_strict

    def validate_manifest_permissions(self, manifest: PluginManifest) -> None:
        """Verify that manifest capabilities align with declared permissions."""
        declared_perms = [PermissionLevel.from_string(p) for p in manifest.permissions]
        max_declared = max(declared_perms) if declared_perms else PermissionLevel.READ

        for cap in manifest.capabilities:
            min_required = CAPABILITY_PERMISSION_MAP.get(cap, PermissionLevel.SAFE_EXECUTE)
            if self.enforce_strict and min_required > max_declared:
                raise PluginPermissionError(
                    f"Plugin '{manifest.id}' declares capability '{cap}' requiring {min_required.name}, "
                    f"but maximum declared permission is {max_declared.name}."
                )

    def validate_tool_registration(self, manifest: PluginManifest, tool_permission: PermissionLevel) -> None:
        """Ensure a tool registered by a plugin does not exceed the plugin's manifest permissions."""
        declared_perms = [PermissionLevel.from_string(p) for p in manifest.permissions]
        max_declared = max(declared_perms) if declared_perms else PermissionLevel.READ

        if tool_permission > max_declared:
            raise PluginPermissionError(
                f"Plugin '{manifest.id}' attempted to register a tool requiring {tool_permission.name}, "
                f"exceeding its declared maximum permission {max_declared.name}."
            )

    def check_capability(self, manifest: PluginManifest, capability: str) -> bool:
        """Check if a plugin has declared a specific capability."""
        return capability in manifest.capabilities
