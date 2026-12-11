"""Built-in tools for plugin management and media playback integration."""

from typing import Any, Optional, Type
from pydantic import BaseModel, Field

from app.integrations.media.base import MediaProvider
from app.logging import get_logger
from app.plugins.manager import PluginManager
from app.security.permissions import PermissionLevel
from app.tools.base import BaseTool, ToolResult

logger = get_logger("tools.plugin_tools")


# =============================================================================
# Tool 1: List Plugins
# =============================================================================
class ListPluginsInput(BaseModel):
    enabled_only: Optional[bool] = Field(default=False, description="Filter to only show currently enabled plugins")


class ListPluginsTool(BaseTool):
    """Tool to list installed, discovered, and active plugins."""

    def __init__(self, plugin_manager: PluginManager):
        self.plugin_manager = plugin_manager

    @property
    def name(self) -> str:
        return "list_plugins"

    @property
    def description(self) -> str:
        return "List all discovered and installed plugins, showing version, state (ENABLED/DISABLED), health, and tools provided."

    @property
    def required_permission(self) -> PermissionLevel:
        return PermissionLevel.READ

    @property
    def input_schema(self) -> Type[BaseModel]:
        return ListPluginsInput

    def execute(self, params: BaseModel) -> ToolResult:
        try:
            p_args = params.model_dump() if hasattr(params, "model_dump") else {}
            enabled_only = p_args.get("enabled_only", False)

            plugins = self.plugin_manager.list_plugins()
            if enabled_only:
                plugins = [p for p in plugins if p.state.is_active]

            if not plugins:
                return ToolResult.ok(
                    data=[],
                    message="No plugins discovered or active. Place plugins in the 'plugins/' directory.",
                )

            lines = [f"Found {len(plugins)} plugin(s):"]
            for p in plugins:
                tools_str = f"Tools: {', '.join(p.tools)}" if p.tools else "No tools"
                lines.append(f"• [{p.state.value}] {p.name} (v{p.version}, id='{p.id}') - {p.description}")
                lines.append(f"  {tools_str} | Health: {p.health.value}")

            return ToolResult.ok(
                data=[p.model_dump() for p in plugins],
                message="\n".join(lines),
            )
        except Exception as e:
            return ToolResult.fail(f"Failed listing plugins: {str(e)}")


# =============================================================================
# Tool 2: Get Plugin Info
# =============================================================================
class GetPluginInfoInput(BaseModel):
    plugin_id: str = Field(..., description="Unique alphanumeric identifier of target plugin")


class GetPluginInfoTool(BaseTool):
    """Tool to retrieve detailed metadata for a specific plugin."""

    def __init__(self, plugin_manager: PluginManager):
        self.plugin_manager = plugin_manager

    @property
    def name(self) -> str:
        return "get_plugin_info"

    @property
    def description(self) -> str:
        return "Get detailed metadata, capabilities, permissions, and health status for a specific plugin."

    @property
    def required_permission(self) -> PermissionLevel:
        return PermissionLevel.READ

    @property
    def input_schema(self) -> Type[BaseModel]:
        return GetPluginInfoInput

    def execute(self, params: BaseModel) -> ToolResult:
        try:
            p_args = params.model_dump() if hasattr(params, "model_dump") else {}
            plugin_id = p_args.get("plugin_id", "").strip()

            info = self.plugin_manager.get_plugin_info(plugin_id)
            if not info:
                return ToolResult.fail(f"Plugin '{plugin_id}' not found.")

            lines = [
                f"=== Plugin: {info.name} (v{info.version}) ===",
                f"• ID: {info.id}",
                f"• State: {info.state.value}",
                f"• Health: {info.health.value}",
                f"• Author: {info.author}",
                f"• Description: {info.description}",
                f"• Capabilities: {', '.join(info.capabilities) or 'None'}",
                f"• Permissions: {', '.join(info.permissions)}",
                f"• Provided Tools: {', '.join(info.tools) or 'None'}",
                f"• Event Subscriptions: {', '.join(info.event_subscriptions) or 'None'}",
            ]
            if info.last_error:
                lines.append(f"• Last Error: {info.last_error}")

            return ToolResult.ok(
                data=info.model_dump(),
                message="\n".join(lines),
            )
        except Exception as e:
            return ToolResult.fail(f"Failed retrieving plugin info: {str(e)}")


# =============================================================================
# Tool 3: Enable Plugin
# =============================================================================
class EnablePluginInput(BaseModel):
    plugin_id: str = Field(..., description="Unique identifier of plugin to enable")


class EnablePluginTool(BaseTool):
    """Tool to enable a plugin and register its tools."""

    def __init__(self, plugin_manager: PluginManager):
        self.plugin_manager = plugin_manager

    @property
    def name(self) -> str:
        return "enable_plugin"

    @property
    def description(self) -> str:
        return "Enable a discovered plugin and register its tools into the active JARVIS system. Requires confirmation."

    @property
    def required_permission(self) -> PermissionLevel:
        return PermissionLevel.CONFIRM_REQUIRED

    @property
    def input_schema(self) -> Type[BaseModel]:
        return EnablePluginInput

    def execute(self, params: BaseModel) -> ToolResult:
        try:
            p_args = params.model_dump() if hasattr(params, "model_dump") else {}
            plugin_id = p_args.get("plugin_id", "").strip()

            ok = self.plugin_manager.enable_plugin(plugin_id)
            if ok:
                info = self.plugin_manager.get_plugin_info(plugin_id)
                tools_str = f" (Registered tools: {', '.join(info.tools)})" if info and info.tools else ""
                return ToolResult.ok(
                    data={"plugin_id": plugin_id, "state": "ENABLED"},
                    message=f"Plugin '{plugin_id}' successfully enabled and activated.{tools_str}",
                )
            else:
                entry = self.plugin_manager.registry.get(plugin_id)
                err_msg = entry.errors[-1] if entry and entry.errors else "Unknown failure"
                return ToolResult.fail(f"Could not enable plugin '{plugin_id}': {err_msg}")
        except Exception as e:
            return ToolResult.fail(f"Error enabling plugin: {str(e)}")


# =============================================================================
# Tool 4: Disable Plugin
# =============================================================================
class DisablePluginInput(BaseModel):
    plugin_id: str = Field(..., description="Unique identifier of plugin to disable")


class DisablePluginTool(BaseTool):
    """Tool to disable a plugin and unregister its tools."""

    def __init__(self, plugin_manager: PluginManager):
        self.plugin_manager = plugin_manager

    @property
    def name(self) -> str:
        return "disable_plugin"

    @property
    def description(self) -> str:
        return "Disable an active plugin and safely remove its tools and event subscriptions. Requires confirmation."

    @property
    def required_permission(self) -> PermissionLevel:
        return PermissionLevel.CONFIRM_REQUIRED

    @property
    def input_schema(self) -> Type[BaseModel]:
        return DisablePluginInput

    def execute(self, params: BaseModel) -> ToolResult:
        try:
            p_args = params.model_dump() if hasattr(params, "model_dump") else {}
            plugin_id = p_args.get("plugin_id", "").strip()

            ok = self.plugin_manager.disable_plugin(plugin_id)
            if ok:
                return ToolResult.ok(
                    data={"plugin_id": plugin_id, "state": "DISABLED"},
                    message=f"Plugin '{plugin_id}' successfully disabled and its tools unregistered.",
                )
            else:
                return ToolResult.fail(f"Could not disable plugin '{plugin_id}'.")
        except Exception as e:
            return ToolResult.fail(f"Error disabling plugin: {str(e)}")


# =============================================================================
# Tool 5: Reload Plugins
# =============================================================================
class ReloadPluginsInput(BaseModel):
    pass


class ReloadPluginsTool(BaseTool):
    """Tool to rescan plugin directories and reload plugins."""

    def __init__(self, plugin_manager: PluginManager):
        self.plugin_manager = plugin_manager

    @property
    def name(self) -> str:
        return "reload_plugins"

    @property
    def description(self) -> str:
        return "Rescan plugin directories and reload discovered plugins."

    @property
    def required_permission(self) -> PermissionLevel:
        return PermissionLevel.SAFE_EXECUTE

    @property
    def input_schema(self) -> Type[BaseModel]:
        return ReloadPluginsInput

    def execute(self, params: BaseModel) -> ToolResult:
        try:
            discovered = self.plugin_manager.discover_plugins()
            return ToolResult.ok(
                data={"discovered_count": len(discovered)},
                message=f"Rescanned plugins: found {len(discovered)} available plugin(s).",
            )
        except Exception as e:
            return ToolResult.fail(f"Failed reloading plugins: {str(e)}")


# =============================================================================
# Tool 6: Get Media Status
# =============================================================================
class GetMediaStatusInput(BaseModel):
    pass


class GetMediaStatusTool(BaseTool):
    """Tool to inspect active media playback and current track."""

    def __init__(self, media_provider: MediaProvider):
        self.media_provider = media_provider

    @property
    def name(self) -> str:
        return "get_media_status"

    @property
    def description(self) -> str:
        return "Get current desktop audio/media playback state and track information."

    @property
    def required_permission(self) -> PermissionLevel:
        return PermissionLevel.READ

    @property
    def input_schema(self) -> Type[BaseModel]:
        return GetMediaStatusInput

    def execute(self, params: BaseModel) -> ToolResult:
        try:
            state = self.media_provider.get_state()
            track = self.media_provider.get_current_track()
            track_desc = f"'{track.title}' by {track.artist}" if track else "No track metadata"
            return ToolResult.ok(
                data={"state": state.value, "track": track.model_dump() if track else None},
                message=f"Media State: {state.value} | Current: {track_desc}",
            )
        except Exception as e:
            return ToolResult.fail(f"Failed getting media status: {str(e)}")


# =============================================================================
# Tool 7: Control Media
# =============================================================================
class ControlMediaInput(BaseModel):
    action: str = Field(..., description="Action to perform: play | pause | resume | next | previous")
    query: Optional[str] = Field(default=None, description="Optional track name or query when action is 'play'")


class ControlMediaTool(BaseTool):
    """Tool to execute media playback actions (play, pause, next, previous)."""

    def __init__(self, media_provider: MediaProvider):
        self.media_provider = media_provider

    @property
    def name(self) -> str:
        return "control_media"

    @property
    def description(self) -> str:
        return "Control media playback: play, pause, resume, skip to next track, or go to previous track."

    @property
    def required_permission(self) -> PermissionLevel:
        return PermissionLevel.SAFE_EXECUTE

    @property
    def input_schema(self) -> Type[BaseModel]:
        return ControlMediaInput

    def execute(self, params: BaseModel) -> ToolResult:
        try:
            p_args = params.model_dump() if hasattr(params, "model_dump") else {}
            action = p_args.get("action", "").strip().lower()
            query = p_args.get("query")

            if action in ("play", "start"):
                self.media_provider.play(query)
                return ToolResult.ok(message=f"Media playback started{f' for {query}' if query else ''}.")
            elif action in ("pause", "stop"):
                self.media_provider.pause()
                return ToolResult.ok(message="Media playback paused.")
            elif action in ("resume", "unpause"):
                self.media_provider.resume()
                return ToolResult.ok(message="Media playback resumed.")
            elif action in ("next", "skip"):
                self.media_provider.next_track()
                track = self.media_provider.get_current_track()
                return ToolResult.ok(message=f"Skipped to next track: {track.title if track else 'Unknown'}.")
            elif action in ("previous", "prev", "back"):
                self.media_provider.previous_track()
                track = self.media_provider.get_current_track()
                return ToolResult.ok(message=f"Returned to previous track: {track.title if track else 'Unknown'}.")
            else:
                return ToolResult.fail(f"Unsupported media action '{action}'. Use play, pause, resume, next, or previous.")
        except Exception as e:
            return ToolResult.fail(f"Media control failed: {str(e)}")
