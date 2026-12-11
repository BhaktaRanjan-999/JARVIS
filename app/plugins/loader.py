"""Dynamic plugin loader using isolated importlib module specs."""

import importlib.util
from pathlib import Path
import sys
from typing import Type
from app.logging import get_logger
from app.plugins.manifest import PluginManifest
from app.plugins.sdk import BasePlugin

logger = get_logger("plugins.loader")


class PluginLoadError(Exception):
    """Raised when a plugin fails to dynamically import or instantiate."""
    pass


class PluginLoader:
    """Safely loads plugin Python classes from filesystem without global namespace pollution."""

    def load_plugin_instance(self, plugin_dir: Path, manifest: PluginManifest) -> BasePlugin:
        """Dynamically load and instantiate the BasePlugin class from entry_point."""
        p_dir = Path(plugin_dir).resolve()
        entry = manifest.entry_point

        if ":" in entry:
            file_name, class_name = entry.split(":", 1)
        else:
            file_name = entry
            class_name = "Plugin"

        if not file_name.endswith(".py"):
            file_name = f"{file_name}.py"

        entry_file = p_dir / file_name
        if not entry_file.is_file():
            raise PluginLoadError(f"Entry point file {file_name} does not exist in {p_dir}")

        # Unique module name to avoid collision across plugins
        mod_name = f"jarvis_plugin_{manifest.id}"

        try:
            spec = importlib.util.spec_from_file_location(mod_name, entry_file)
            if spec is None or spec.loader is None:
                raise PluginLoadError(f"Failed to create module spec for {entry_file}")

            module = importlib.util.module_from_spec(spec)
            sys.modules[mod_name] = module
            spec.loader.exec_module(module)
        except Exception as e:
            logger.error(
                f"Failed to import plugin module '{mod_name}' from {entry_file}: {e}",
                event="plugin_import_failed",
                exc_info=True,
            )
            raise PluginLoadError(f"Module import failed: {str(e)}") from e

        # Extract target class
        if not hasattr(module, class_name):
            raise PluginLoadError(f"Plugin class '{class_name}' not found in {file_name}")

        target_cls = getattr(module, class_name)
        if not isinstance(target_cls, type) or not issubclass(target_cls, BasePlugin):
            raise PluginLoadError(f"Class '{class_name}' must inherit from BasePlugin")

        # Instantiate
        try:
            instance = target_cls()
            logger.debug(f"Instantiated plugin class '{class_name}' for plugin '{manifest.id}'", event="plugin_instantiated")
            return instance
        except Exception as e:
            logger.error(f"Failed instantiating plugin '{manifest.id}': {e}", event="plugin_instantiation_failed", exc_info=True)
            raise PluginLoadError(f"Instantiation failed: {str(e)}") from e
