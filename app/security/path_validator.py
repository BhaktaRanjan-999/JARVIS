"""Security path validation and traversal prevention for Windows desktop operations.

Enforces strict containment of file and directory operations within safe user
spaces, prevents path traversal attacks, and protects critical Windows system directories.
"""

import os
from pathlib import Path
import sys
import tempfile
from typing import Optional

from app.config.paths import get_user_data_dir
from app.logging import get_logger

logger = get_logger("security.path_validator")


class PathValidator:
    """Validates filesystem paths against traversal attacks, restricted system folders, and allowed roots."""

    # Disallowed dangerous file extensions for file creation/writing
    DISALLOWED_EXTENSIONS: set[str] = {
        ".exe", ".bat", ".cmd", ".vbs", ".js", ".ps1", ".scr", ".pif",
        ".com", ".hta", ".wsf", ".dll", ".sys", ".drv", ".reg", ".msi",
    }

    # Safe text/data file extensions allowed for file creation
    SAFE_CREATION_EXTENSIONS: set[str] = {
        ".txt", ".md", ".json", ".csv", ".log", ".py", ".yaml", ".yml",
        ".html", ".xml", ".ini", ".cfg", ".toml", ".rst",
    }

    @classmethod
    def get_allowed_roots(cls) -> list[Path]:
        """Return the list of safe canonical root directories permitted for operations."""
        home = Path.home().resolve()
        roots = [
            home / "Desktop",
            home / "Documents",
            home / "Downloads",
            home / "Pictures",
            home / "Videos",
            home / "Music",
            get_user_data_dir().resolve(),
            Path.cwd().resolve(),
            Path(tempfile.gettempdir()).resolve(),
        ]
        # Return only unique, existing paths that are not forbidden system directories
        forbidden = set(cls.get_forbidden_system_roots())
        valid = []
        seen = set()
        for r in roots:
            resolved_str = str(r).lower()
            if resolved_str in forbidden:
                continue
            if any(resolved_str.startswith(f + "\\") or resolved_str.startswith(f + "/") for f in forbidden):
                continue
            if resolved_str not in seen:
                seen.add(resolved_str)
                valid.append(r)
        return valid

    @classmethod
    def get_forbidden_system_roots(cls) -> list[str]:
        """Return canonical paths of sensitive Windows directories that must never be modified."""
        forbidden = [
            os.environ.get("SystemRoot", r"C:\Windows"),
            os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32"),
            os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "SysWOW64"),
            os.environ.get("ProgramFiles", r"C:\Program Files"),
            os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"),
            os.environ.get("ProgramData", r"C:\ProgramData"),
        ]
        return [os.path.abspath(f).lower() for f in forbidden if f]

    @classmethod
    def resolve_known_directory(cls, name_or_alias: str) -> Optional[Path]:
        """Resolve a natural language folder name to a safe user directory."""
        raw = name_or_alias.strip()
        # If it looks like an explicit filesystem path, don't match as an alias
        if "\\" in raw or "/" in raw or (len(raw) > 1 and raw[1] == ":"):
            return None

        key = raw.lower()
        home = Path.home().resolve()

        alias_map = {
            "desktop": home / "Desktop",
            "documents": home / "Documents",
            "document": home / "Documents",
            "docs": home / "Documents",
            "downloads": home / "Downloads",
            "download": home / "Downloads",
            "pictures": home / "Pictures",
            "photos": home / "Pictures",
            "videos": home / "Videos",
            "music": home / "Music",
            "project": Path.cwd().resolve(),
            "projects": Path.cwd().resolve(),
            "workspace": Path.cwd().resolve(),
            "cwd": Path.cwd().resolve(),
            "screenshots": (get_user_data_dir() / "data" / "screenshots").resolve(),
            "temp": Path(tempfile.gettempdir()).resolve(),
        }

        forbidden = set(cls.get_forbidden_system_roots())

        if key in alias_map:
            target = alias_map[key]
            target_str = str(target).lower()
            if target_str not in forbidden and not any(target_str.startswith(f + "\\") for f in forbidden):
                target.mkdir(parents=True, exist_ok=True)
            return target

        # Check if user passed e.g. "my documents" or "downloads folder"
        for alias, path in alias_map.items():
            if alias in key.split():
                path_str = str(path).lower()
                if path_str not in forbidden and not any(path_str.startswith(f + "\\") for f in forbidden):
                    path.mkdir(parents=True, exist_ok=True)
                return path

        return None

        return None

    @classmethod
    def validate_safe_path(
        cls,
        target_path: str | Path,
        base_dir: Optional[str | Path] = None,
        allow_create: bool = False,
        require_safe_extension: bool = False,
    ) -> tuple[bool, Path, Optional[str]]:
        """Validate and resolve a filesystem path.
        
        Args:
            target_path: The user-supplied or AI-supplied path.
            base_dir: Optional constraining base directory. If provided, target must reside within it.
            allow_create: If True, target need not exist yet, but parent must exist or be valid.
            require_safe_extension: If True, enforce safe document/text extensions (for file creation).

        Returns:
            (is_safe, resolved_path, failure_reason)
        """
        raw_str = str(target_path).strip()
        if not raw_str:
            return False, Path(), "Path cannot be empty."

        # Null byte check
        if "\0" in raw_str:
            return False, Path(), "Path contains invalid null byte characters."

        # Check for explicit traversal components before resolution
        parts = Path(raw_str).parts
        if ".." in parts:
            logger.warning(f"Path traversal attempt detected in path: '{raw_str}'", event="path_traversal_detected")

        try:
            resolved = Path(raw_str).expanduser().resolve()
        except Exception as e:
            return False, Path(), f"Failed to resolve path '{raw_str}': {e}"

        resolved_str = str(resolved).lower()

        # 1. Check against forbidden Windows system directories
        for forbidden in cls.get_forbidden_system_roots():
            if resolved_str == forbidden or resolved_str.startswith(forbidden + "\\") or resolved_str.startswith(forbidden + "/"):
                msg = f"Access to Windows system directory '{forbidden}' is strictly restricted."
                logger.warning(msg, event="restricted_system_path_blocked", path=str(resolved))
                return False, resolved, msg

        # 2. Check root drives directly (e.g. C:\ or D:\)
        if len(resolved.parts) <= 1:
            return False, resolved, f"Direct root directory access ('{resolved}') is restricted."

        # 3. If a specific base directory is provided, ensure containment
        if base_dir:
            base_resolved = Path(base_dir).expanduser().resolve()
            try:
                resolved.relative_to(base_resolved)
            except ValueError:
                msg = f"Path '{resolved}' escapes base directory '{base_resolved}'."
                logger.warning(msg, event="path_escape_blocked", path=str(resolved), base=str(base_resolved))
                return False, resolved, msg
        else:
            # 4. Otherwise, verify path is within one of the safe allowed roots
            allowed_roots = cls.get_allowed_roots()
            is_in_safe_root = False
            for root in allowed_roots:
                try:
                    resolved.relative_to(root)
                    is_in_safe_root = True
                    break
                except ValueError:
                    continue

            if not is_in_safe_root:
                msg = f"Path '{resolved}' is not located in any approved user directory."
                logger.warning(msg, event="unapproved_root_path", path=str(resolved))
                return False, resolved, msg

        # 5. Check extension if file creation/writing is requested
        if require_safe_extension:
            suffix = resolved.suffix.lower()
            if suffix in cls.DISALLOWED_EXTENSIONS:
                msg = f"Creation of executable or script files with extension '{suffix}' is strictly blocked."
                logger.warning(msg, event="disallowed_extension_blocked", ext=suffix)
                return False, resolved, msg
            if suffix and suffix not in cls.SAFE_CREATION_EXTENSIONS:
                msg = f"Extension '{suffix}' is not in the allowed safe text/data extensions list."
                logger.warning(msg, event="unsafe_extension_blocked", ext=suffix)
                return False, resolved, msg

        # 6. Existence verification if not creating
        if not allow_create and not resolved.exists():
            return False, resolved, f"Path does not exist: {resolved}"

        return True, resolved, None
