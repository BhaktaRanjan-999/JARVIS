"""Central PluginManager coordinating discovery, validation, loading, lifecycle, and safety boundaries."""

from pathlib import Path
from typing import Any, Optional
from app.config.paths import get_user_data_dir, get_resource_dir, resolve_data_path
from app.config.settings import PluginSettings
from app.logging import get_logger
from app.plugins.config import PluginConfigManager, PluginSecretManager
from app.plugins.context import PluginContext
from app.plugins.events import EventBus
from app.plugins.loader import PluginLoader
from app.plugins.manifest import PluginManifest
from app.plugins.models import PluginInfo, PluginLifecycleState
from app.plugins.permissions import PluginPermissionManager
from app.plugins.registry import PluginEntry, PluginRegistry
from app.plugins.validator import PluginValidator
from app.tools.registry import ToolRegistry

logger = get_logger("plugins.manager")


class PluginManager:
    """Orchestrates the entire lifecycle and capability sandboxing of plugins and skills."""

    def __init__(
        self,
        settings: PluginSettings,
        tool_registry: ToolRegistry,
        event_bus: Optional[EventBus] = None,
        config_manager: Optional[PluginConfigManager] = None,
        secret_manager: Optional[PluginSecretManager] = None,
        permission_manager: Optional[PluginPermissionManager] = None,
        notification_service: Optional[Any] = None,
        audit_repo: Optional[Any] = None,
        base_dir: Optional[Path] = None,
    ):
        self.settings = settings
        self.tool_registry = tool_registry
        self._custom_base_dir = base_dir is not None
        self.base_dir = Path(base_dir or get_user_data_dir()).resolve()
        self.event_bus = event_bus or EventBus()
        state_path = resolve_data_path(settings.state_file, base_dir=self.base_dir)
        secrets_path = resolve_data_path(settings.secrets_file, base_dir=self.base_dir)
        self.config_manager = config_manager or PluginConfigManager(state_path)
        self.secret_manager = secret_manager or PluginSecretManager(secrets_path)
        self.permission_manager = permission_manager or PluginPermissionManager(
            enforce_strict=settings.enforce_strict_permissions
        )
        self.notification_service = notification_service
        self.audit_repo = audit_repo

        self.registry = PluginRegistry()
        self.validator = PluginValidator(self.permission_manager)
        self.loader = PluginLoader()

    def discover_plugins(self) -> list[PluginInfo]:
        """Scan configured plugin and skill directories for manifest files."""
        discovered: list[PluginInfo] = []
        if not self.settings.enabled:
            logger.info("Plugin subsystem is disabled by configuration.", event="plugins_disabled")
            return []

        for p_dir_rel in self.settings.plugin_dirs:
            p_rel = Path(p_dir_rel)
            candidate_roots = []
            if p_rel.is_absolute():
                candidate_roots.append(p_rel)
            else:
                user_dir = (self.base_dir / p_rel).resolve()
                candidate_roots.append(user_dir)
                if not self._custom_base_dir:
                    res_dir = (get_resource_dir() / p_rel).resolve()
                    if res_dir != user_dir and res_dir not in candidate_roots:
                        candidate_roots.append(res_dir)

            for p_dir in candidate_roots:
                if not p_dir.is_dir():
                    continue

                for candidate in p_dir.iterdir():
                    if candidate.is_dir() and not candidate.name.startswith((".", "_")):
                        # Check for manifest
                        manifest_file = candidate / "manifest.json"
                        if not manifest_file.is_file():
                            manifest_file = candidate / "manifest.yaml"
                        if not manifest_file.is_file():
                            manifest_file = candidate / "manifest.yml"

                        if manifest_file.is_file():
                            plugin_id = candidate.name
                            entry = self.registry.get(plugin_id)
                            if not entry:
                                entry = self.registry.register_discovered(plugin_id, candidate)
                                logger.info(f"Discovered plugin '{plugin_id}' at {candidate}", event="plugin_discovered")
                                self._audit_log("plugin_discovered", {"plugin_id": plugin_id, "path": str(candidate)})
                            discovered.append(entry.to_info())

        return discovered

    def validate_plugin(self, plugin_id: str) -> tuple[bool, list[str]]:
        """Run pre-flight validation on manifest and structure."""
        entry = self.registry.get(plugin_id)
        if not entry:
            return False, [f"Plugin '{plugin_id}' is not registered or discovered."]

        entry.state = PluginLifecycleState.VALIDATING
        is_valid, errors, warnings, manifest = self.validator.validate_plugin_directory(entry.directory)
        entry.errors = errors
        entry.warnings = warnings
        entry.manifest = manifest

        if is_valid and manifest:
            entry.state = PluginLifecycleState.VALIDATED
            return True, []
        else:
            entry.state = PluginLifecycleState.FAILED
            logger.warning(f"Plugin '{plugin_id}' failed validation: {errors}", event="plugin_validation_failed")
            self._audit_log("plugin_validation_failed", {"plugin_id": plugin_id, "errors": errors})
            return False, errors

    def load_plugin(self, plugin_id: str) -> bool:
        """Validate, load module, create PluginContext, and call initialize."""
        entry = self.registry.get(plugin_id)
        if not entry:
            logger.error(f"Cannot load unknown plugin '{plugin_id}'", event="plugin_not_found")
            return False

        # 1. Validate if not already validated
        if entry.state in (PluginLifecycleState.DISCOVERED, PluginLifecycleState.FAILED):
            valid, errors = self.validate_plugin(plugin_id)
            if not valid:
                return False

        manifest = entry.manifest
        if not manifest:
            entry.state = PluginLifecycleState.FAILED
            return False

        entry.state = PluginLifecycleState.LOADING
        try:
            # 2. Instantiate BasePlugin subclass
            instance = self.loader.load_plugin_instance(entry.directory, manifest)
            entry.instance = instance
            entry.state = PluginLifecycleState.LOADED

            # 3. Create sandboxed Context
            context = PluginContext(
                manifest=manifest,
                tool_registry=self.tool_registry,
                event_bus=self.event_bus,
                config_manager=self.config_manager,
                secret_manager=self.secret_manager,
                permission_manager=self.permission_manager,
                notification_service=self.notification_service,
                audit_repo=self.audit_repo,
            )
            entry.context = context
            instance.bind_context(context)

            # 4. Initialize
            entry.state = PluginLifecycleState.INITIALIZING
            success = instance.initialize(context)
            if success:
                entry.state = PluginLifecycleState.INITIALIZED
                context.health.mark_healthy()
                logger.info(f"Plugin '{plugin_id}' successfully initialized.", event="plugin_initialized")
                self._audit_log("plugin_initialized", {"plugin_id": plugin_id})
                return True
            else:
                entry.state = PluginLifecycleState.FAILED
                entry.errors.append("initialize() returned False")
                context.health.mark_error("initialize() returned False")
                return False
        except Exception as e:
            entry.state = PluginLifecycleState.FAILED
            entry.errors.append(str(e))
            if entry.context:
                entry.context.health.mark_error(str(e))
            logger.error(f"Plugin '{plugin_id}' failed during load/initialize: {e}", event="plugin_load_error", exc_info=True)
            self._audit_log("plugin_load_error", {"plugin_id": plugin_id, "error": str(e)})
            return False

    def enable_plugin(self, plugin_id: str) -> bool:
        """Enable plugin, register its tools in ToolRegistry, and persist state."""
        entry = self.registry.get(plugin_id)
        if not entry:
            return False

        if entry.state != PluginLifecycleState.INITIALIZED and not entry.state.is_active:
            # Attempt to load first
            ok = self.load_plugin(plugin_id)
            if not ok:
                return False

        entry.state = PluginLifecycleState.REGISTERING
        try:
            if entry.instance:
                entry.instance.on_enable()

            entry.state = PluginLifecycleState.ENABLED
            self.config_manager.set_enabled(plugin_id, True)

            # Emit lifecycle event
            self.event_bus.emit("PLUGIN_ENABLED", {"plugin_id": plugin_id}, source_plugin="jarvis")
            logger.info(f"Plugin '{plugin_id}' enabled successfully.", event="plugin_enabled")
            self._audit_log("plugin_enabled", {"plugin_id": plugin_id})
            return True
        except Exception as e:
            entry.state = PluginLifecycleState.FAILED
            entry.errors.append(str(e))
            if entry.context:
                entry.context.health.mark_error(str(e))
            logger.error(f"Failed enabling plugin '{plugin_id}': {e}", event="plugin_enable_failed", exc_info=True)
            self._audit_log("plugin_enable_failed", {"plugin_id": plugin_id, "error": str(e)})
            return False

    def disable_plugin(self, plugin_id: str) -> bool:
        """Disable plugin, safely unregister its tools and event listeners, and persist state."""
        entry = self.registry.get(plugin_id)
        if not entry:
            return False

        entry.state = PluginLifecycleState.DISABLING
        try:
            # 1. Unregister all tools belonging to this plugin
            if entry.context:
                for tool_name in list(entry.context.registered_tools):
                    self.tool_registry.unregister(tool_name)
                entry.context.registered_tools.clear()

            # 2. Unsubscribe all event listeners
            self.event_bus.unsubscribe_all(plugin_id)
            if entry.context:
                entry.context.subscribed_events.clear()

            # 3. Call on_disable hook
            if entry.instance:
                try:
                    entry.instance.on_disable()
                except Exception as ex:
                    logger.warning(f"Error in on_disable hook for plugin '{plugin_id}': {ex}")

            entry.state = PluginLifecycleState.DISABLED
            self.config_manager.set_enabled(plugin_id, False)

            # Emit lifecycle event
            self.event_bus.emit("PLUGIN_DISABLED", {"plugin_id": plugin_id}, source_plugin="jarvis")
            logger.info(f"Plugin '{plugin_id}' disabled successfully.", event="plugin_disabled")
            self._audit_log("plugin_disabled", {"plugin_id": plugin_id})
            return True
        except Exception as e:
            entry.state = PluginLifecycleState.FAILED
            entry.errors.append(str(e))
            logger.error(f"Error disabling plugin '{plugin_id}': {e}", event="plugin_disable_failed", exc_info=True)
            return False

    def restart_plugin(self, plugin_id: str) -> bool:
        """Disable, reload, and re-enable a plugin."""
        self.disable_plugin(plugin_id)
        return self.enable_plugin(plugin_id)

    def initialize_all(self) -> None:
        """Discover all plugins and automatically enable previously enabled plugins."""
        self.discover_plugins()
        for entry in self.registry.list_all():
            is_enabled_saved = self.config_manager.is_enabled(entry.plugin_id, default=self.settings.auto_enable_discovered)
            if is_enabled_saved:
                logger.info(f"Auto-enabling active plugin '{entry.plugin_id}'...", event="plugin_auto_enabling")
                self.enable_plugin(entry.plugin_id)

    def shutdown_all(self) -> None:
        """Gracefully shut down all plugins on system exit."""
        logger.info("Shutting down all active plugins...", event="plugins_shutdown_begin")
        for entry in self.registry.list_all():
            if entry.state.is_active or entry.instance:
                entry.state = PluginLifecycleState.SHUTTING_DOWN
                # Unregister tools and events
                if entry.context:
                    for tool_name in list(entry.context.registered_tools):
                        self.tool_registry.unregister(tool_name)
                    entry.context.registered_tools.clear()

                self.event_bus.unsubscribe_all(entry.plugin_id)

                if entry.instance:
                    try:
                        entry.instance.shutdown()
                    except Exception as ex:
                        logger.warning(f"Error during shutdown for plugin '{entry.plugin_id}': {ex}")

                entry.state = PluginLifecycleState.SHUTDOWN

    def get_plugin_info(self, plugin_id: str) -> Optional[PluginInfo]:
        entry = self.registry.get(plugin_id)
        return entry.to_info() if entry else None

    def list_plugins(self) -> list[PluginInfo]:
        return [e.to_info() for e in self.registry.list_all()]

    def _audit_log(self, action: str, details: dict[str, Any]) -> None:
        if self.audit_repo:
            try:
                self.audit_repo.log_event(
                    action=f"plugin_system:{action}",
                    user="plugin_manager",
                    status="SUCCESS",
                    details=details,
                )
            except Exception as ex:
                logger.debug(f"Audit log failed: {ex}")
