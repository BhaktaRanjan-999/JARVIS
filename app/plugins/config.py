"""Isolated configuration and secret management for JARVIS plugins."""

import json
from pathlib import Path
from typing import Any, Optional
from app.logging import get_logger

logger = get_logger("plugins.config")


class PluginConfigManager:
    """Manages persistent plugin states, preferences, and configuration parameters."""

    def __init__(self, state_file_path: Path):
        self.state_file = Path(state_file_path).resolve()
        self._state_data: dict[str, Any] = {"plugins": {}, "enabled_plugins": []}
        self._load()

    def _load(self) -> None:
        """Load state data from disk if file exists."""
        if self.state_file.is_file():
            try:
                text = self.state_file.read_text(encoding="utf-8")
                self._state_data = json.loads(text)
            except Exception as e:
                logger.warning(f"Could not load plugin state from {self.state_file}: {e}", event="plugin_state_load_failed")
                self._state_data = {"plugins": {}, "enabled_plugins": []}
        else:
            self._save()

    def _save(self) -> None:
        """Persist state data to disk atomically."""
        try:
            self.state_file.parent.mkdir(parents=True, exist_ok=True)
            temp_file = self.state_file.with_suffix(".tmp")
            temp_file.write_text(json.dumps(self._state_data, indent=2), encoding="utf-8")
            temp_file.replace(self.state_file)
        except Exception as e:
            logger.error(f"Failed saving plugin state to {self.state_file}: {e}", event="plugin_state_save_failed")

    def is_enabled(self, plugin_id: str, default: bool = False) -> bool:
        """Check if plugin is recorded as enabled in state."""
        return plugin_id in self._state_data.get("enabled_plugins", [])

    def set_enabled(self, plugin_id: str, enabled: bool) -> None:
        """Update and persist enabled status for a plugin."""
        enabled_list: list[str] = self._state_data.setdefault("enabled_plugins", [])
        if enabled and plugin_id not in enabled_list:
            enabled_list.append(plugin_id)
        elif not enabled and plugin_id in enabled_list:
            enabled_list.remove(plugin_id)
        self._save()

    def get_plugin_config(self, plugin_id: str, key: str, default: Any = None) -> Any:
        """Retrieve a specific configuration parameter for a plugin."""
        plugin_configs = self._state_data.setdefault("plugins", {}).setdefault(plugin_id, {})
        return plugin_configs.get(key, default)

    def set_plugin_config(self, plugin_id: str, key: str, value: Any) -> None:
        """Set and persist a configuration parameter for a plugin."""
        plugin_configs = self._state_data.setdefault("plugins", {}).setdefault(plugin_id, {})
        plugin_configs[key] = value
        self._save()

    def get_all_plugin_configs(self, plugin_id: str) -> dict[str, Any]:
        """Return a copy of all configurations for a plugin."""
        return dict(self._state_data.setdefault("plugins", {}).setdefault(plugin_id, {}))


class PluginSecretManager:
    """Provides isolated, secure secret storage for plugins with strict boundary enforcement."""

    def __init__(self, secrets_file_path: Path):
        self.secrets_file = Path(secrets_file_path).resolve()
        self._secrets: dict[str, dict[str, str]] = {}
        self._load()

    def _load(self) -> None:
        """Load secrets from file if available."""
        if self.secrets_file.is_file():
            try:
                text = self.secrets_file.read_text(encoding="utf-8")
                self._secrets = json.loads(text)
            except Exception as e:
                logger.warning(f"Failed loading secrets from {self.secrets_file}: {e}", event="plugin_secrets_load_failed")
                self._secrets = {}
        else:
            self._save()

    def _save(self) -> None:
        """Save secrets to disk safely."""
        try:
            self.secrets_file.parent.mkdir(parents=True, exist_ok=True)
            temp_file = self.secrets_file.with_suffix(".tmp")
            temp_file.write_text(json.dumps(self._secrets, indent=2), encoding="utf-8")
            temp_file.replace(self.secrets_file)
        except Exception as e:
            logger.error(f"Failed saving secrets to {self.secrets_file}: {e}", event="plugin_secrets_save_failed")

    def get_secret(self, requesting_plugin_id: str, target_plugin_id: str, secret_key: str) -> Optional[str]:
        """Retrieve a secret, strictly ensuring Plugin A cannot read Plugin B's secrets."""
        if requesting_plugin_id != target_plugin_id:
            logger.warning(
                f"Unauthorized secret access attempt: Plugin '{requesting_plugin_id}' requested secret for '{target_plugin_id}'",
                event="plugin_secret_access_violation",
            )
            return None

        plugin_secrets = self._secrets.get(target_plugin_id, {})
        return plugin_secrets.get(secret_key)

    def set_secret(self, plugin_id: str, secret_key: str, secret_value: str) -> None:
        """Store a secret for a specific plugin."""
        if plugin_id not in self._secrets:
            self._secrets[plugin_id] = {}
        self._secrets[plugin_id][secret_key] = secret_value
        self._save()
        logger.debug(f"Secret '{secret_key}' updated for plugin '{plugin_id}'", event="plugin_secret_set")

    def delete_secret(self, plugin_id: str, secret_key: str) -> bool:
        """Remove a secret from store."""
        if plugin_id in self._secrets and secret_key in self._secrets[plugin_id]:
            del self._secrets[plugin_id][secret_key]
            self._save()
            return True
        return False
