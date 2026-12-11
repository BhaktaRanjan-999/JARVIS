"""Validation engine for plugin manifests, directory structures, and safety constraints."""

from pathlib import Path
from typing import Any
from app.logging import get_logger
from app.plugins.manifest import PluginManifest, PluginManifestValidationError
from app.plugins.permissions import PluginPermissionManager

logger = get_logger("plugins.validator")


class PluginValidator:
    """Pre-flight validator checking structure, manifest schema, and capability safety."""

    def __init__(self, permission_manager: PluginPermissionManager, jarvis_version: str = "1.0.0"):
        self.permission_manager = permission_manager
        self.jarvis_version = jarvis_version

    def validate_plugin_directory(self, plugin_dir: Path) -> tuple[bool, list[str], list[str], PluginManifest | None]:
        """Validate an entire plugin folder prior to loading.

        Returns: (is_valid, errors, warnings, parsed_manifest)
        """
        p = Path(plugin_dir).resolve()
        errors: list[str] = []
        warnings: list[str] = []
        manifest: PluginManifest | None = None

        if not p.is_dir():
            return False, [f"Path is not a directory: {p}"], [], None

        # 1. Manifest Presence
        manifest_file = p / "manifest.json"
        if not manifest_file.is_file():
            manifest_file = p / "manifest.yaml"
            if not manifest_file.is_file():
                manifest_file = p / "manifest.yml"
                if not manifest_file.is_file():
                    return False, [f"No manifest.json or manifest.yaml found in {p.name}"], [], None

        # 2. Manifest Schema Validation
        try:
            manifest = PluginManifest.from_file(manifest_file)
        except PluginManifestValidationError as me:
            return False, [f"Manifest validation error: {str(me)}"], [], None
        except Exception as e:
            return False, [f"Unexpected error parsing manifest: {str(e)}"], [], None

        # 3. Version Compatibility Check
        try:
            min_ver = [int(x) for x in manifest.min_jarvis_version.split(".")[:2]]
            cur_ver = [int(x) for x in self.jarvis_version.split(".")[:2]]
            if min_ver > cur_ver:
                errors.append(
                    f"Incompatible version: Plugin requires JARVIS >= {manifest.min_jarvis_version}, current is {self.jarvis_version}"
                )
        except Exception:
            warnings.append(f"Could not strictly verify version string: {manifest.min_jarvis_version}")

        # 4. Entry Point Existence
        entry = manifest.entry_point
        file_part = entry.split(":")[0] if ":" in entry else entry
        if not file_part.endswith(".py"):
            file_part = f"{file_part}.py"

        entry_path = p / file_part
        if not entry_path.is_file():
            errors.append(f"Entry point file '{file_part}' not found in plugin directory {p.name}")

        # 5. Permission / Capability Validation
        try:
            self.permission_manager.validate_manifest_permissions(manifest)
        except Exception as pe:
            errors.append(f"Permission/Capability validation failure: {str(pe)}")

        # 6. Documentation Check (Warning only)
        readme = p / "README.md"
        if not readme.is_file():
            warnings.append(f"Plugin {manifest.id} is missing a README.md")

        is_valid = len(errors) == 0
        return is_valid, errors, warnings, manifest
