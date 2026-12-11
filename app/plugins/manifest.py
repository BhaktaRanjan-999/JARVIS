"""Strict manifest definition and validation for JARVIS plugins."""

import json
from pathlib import Path
import re
from typing import Any, Optional
from pydantic import BaseModel, Field, field_validator, model_validator

from app.security.permissions import PermissionLevel


class PluginManifestValidationError(Exception):
    """Raised when a plugin manifest fails schema or safety validation."""
    pass


class PluginManifest(BaseModel):
    """Strictly typed and validated manifest declaration for an extensible plugin."""

    id: str = Field(..., description="Unique alphanumeric identifier (e.g. 'system_summary' or 'spotify')")
    name: str = Field(..., description="Human-readable display name")
    version: str = Field(default="1.0.0", description="Semantic version string (e.g. '1.0.0')")
    description: str = Field(default="", description="Detailed summary of plugin purpose and features")
    author: str = Field(default="Unknown", description="Plugin creator or organization")
    min_jarvis_version: str = Field(default="1.0.0", description="Minimum compatible JARVIS engine version")
    entry_point: str = Field(..., description="Target module/file and class (e.g. 'plugin:MyPlugin' or 'main.py:MyPlugin')")
    capabilities: list[str] = Field(default_factory=list, description="Declared capability domains")
    permissions: list[str] = Field(
        default_factory=lambda: ["READ"],
        description="Declared required permission tiers: READ | SAFE_EXECUTE | CONFIRM_REQUIRED | SENSITIVE | ADMIN",
    )
    config_schema: dict[str, Any] = Field(default_factory=dict, description="JSON schema defining configurable options")
    dependencies: list[str] = Field(default_factory=list, description="Required Python packages or external prerequisites")
    event_subscriptions: list[str] = Field(default_factory=list, description="Approved events the plugin listens to")
    event_emissions: list[str] = Field(default_factory=list, description="Events emitted by this plugin")

    @field_validator("id")
    @classmethod
    def validate_id(cls, v: str) -> str:
        clean = v.strip()
        if not clean:
            raise PluginManifestValidationError("Plugin id cannot be empty.")
        if not re.match(r"^[a-zA-Z0-9_\-\.]+$", clean):
            raise PluginManifestValidationError(
                f"Invalid plugin id '{clean}'. Must contain only alphanumeric characters, dashes, underscores, or dots."
            )
        return clean

    @field_validator("version")
    @classmethod
    def validate_version(cls, v: str) -> str:
        clean = v.strip()
        if not re.match(r"^\d+\.\d+(\.\d+)?(-[a-zA-Z0-9\.]+)?$", clean):
            raise PluginManifestValidationError(f"Invalid semantic version format '{clean}'. Must follow x.y.z format.")
        return clean

    @field_validator("entry_point")
    @classmethod
    def validate_entry_point(cls, v: str) -> str:
        clean = v.strip()
        if not clean:
            raise PluginManifestValidationError("Plugin entry_point cannot be empty.")
        if ":" not in clean and not clean.endswith(".py"):
            raise PluginManifestValidationError(
                f"Invalid entry_point '{clean}'. Must be in 'module:ClassName' or 'script.py:ClassName' format."
            )
        return clean

    @field_validator("permissions")
    @classmethod
    def validate_permissions(cls, v: list[str]) -> list[str]:
        validated = []
        for p in v:
            norm = str(p).strip().upper()
            try:
                PermissionLevel.from_string(norm)
            except ValueError:
                raise PluginManifestValidationError(f"Invalid permission tier '{p}' in manifest.")
            validated.append(norm)
        return validated or ["READ"]

    @model_validator(mode="after")
    def validate_safety(self) -> "PluginManifest":
        # Disallow ADMIN permission in manifest unless explicitly audited
        if "ADMIN" in self.permissions:
            raise PluginManifestValidationError(
                f"Plugin '{self.id}' requests ADMIN permission. Untrusted plugins cannot declare ADMIN."
            )
        return self

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "PluginManifest":
        """Instantiate and strictly validate from dictionary data."""
        try:
            return cls.model_validate(data)
        except Exception as e:
            raise PluginManifestValidationError(f"Manifest schema validation failed: {str(e)}") from e

    @classmethod
    def from_file(cls, file_path: Path) -> "PluginManifest":
        """Load manifest from JSON or YAML file with strict error handling."""
        p = Path(file_path).resolve()
        if not p.is_file():
            raise PluginManifestValidationError(f"Manifest file not found: {p}")

        try:
            text = p.read_text(encoding="utf-8")
        except Exception as e:
            raise PluginManifestValidationError(f"Could not read manifest file {p}: {e}") from e

        if p.suffix.lower() == ".json":
            try:
                data = json.loads(text)
            except Exception as e:
                raise PluginManifestValidationError(f"Malformed JSON in manifest {p.name}: {e}") from e
        elif p.suffix.lower() in (".yaml", ".yml"):
            try:
                import yaml
                data = yaml.safe_load(text)
            except Exception as e:
                raise PluginManifestValidationError(f"Malformed YAML in manifest {p.name}: {e}") from e
        else:
            # Default to JSON
            try:
                data = json.loads(text)
            except Exception as e:
                raise PluginManifestValidationError(f"Unsupported manifest format: {p.suffix}") from e

        if not isinstance(data, dict):
            raise PluginManifestValidationError(f"Manifest content must be a JSON/YAML object, got {type(data).__name__}")

        return cls.from_dict(data)
