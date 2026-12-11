"""Permission level definitions and classification."""

from enum import IntEnum
from typing import Any, Self


class PermissionLevel(IntEnum):
    """Hierarchical permission levels governing tool execution and system access.

    READ (1):
        Safe read-only operations (e.g., system status, time, reading non-sensitive files).
    SAFE_EXECUTE (2):
        Idempotent or low-risk operations (e.g., standard calculator, basic string processing).
    CONFIRM_REQUIRED (3):
        State-altering operations requiring explicit user confirmation before proceeding
        (e.g., creating/modifying files, launching desktop apps, killing non-critical tasks).
    SENSITIVE (4):
        High-risk operations involving credentials, browser automation, or network access
        (e.g., credential access, web scraping, automation scripts).
    ADMIN (5):
        Privileged system-level modifications (e.g., Windows registry editing, service control,
        installing drivers/software). Strictly blocked by default.
    """

    READ = 1
    SAFE_EXECUTE = 2
    CONFIRM_REQUIRED = 3
    SENSITIVE = 4
    ADMIN = 5

    @classmethod
    def from_string(cls, name: Any) -> "PermissionLevel":
        """Convert a case-insensitive string name or int to a PermissionLevel."""
        if isinstance(name, cls):
            return name
        if isinstance(name, int) or (isinstance(name, str) and name.isdigit()):
            return cls(int(name))
        normalized = str(name).strip().upper()
        try:
            return cls[normalized]
        except KeyError:
            valid = ", ".join(m.name for m in cls)
            raise ValueError(f"Unknown permission level '{name}'. Must be one of: {valid}")

    def requires_confirmation(self) -> bool:
        """Return True if this permission level inherently requires user confirmation."""
        return self >= PermissionLevel.CONFIRM_REQUIRED
