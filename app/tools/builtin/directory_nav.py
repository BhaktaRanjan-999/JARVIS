"""Safe directory navigation tool for opening user folders in Windows Explorer.

Enforces strict path validation and prevents access to sensitive system directories.
"""

import os
from pathlib import Path
import subprocess
import sys
from typing import Optional, Type
from pydantic import BaseModel, Field

from app.logging import get_logger
from app.security.path_validator import PathValidator
from app.security.permissions import PermissionLevel
from app.tools.base import BaseTool, ToolResult

logger = get_logger("tools.directory_nav")


class OpenFolderInput(BaseModel):
    """Input parameters for OpenFolderTool."""
    folder_path: str = Field(
        ...,
        description="Folder path or known alias to open (e.g. 'downloads', 'documents', 'desktop', 'project', 'cwd').",
    )
    dry_run: bool = Field(
        default=False,
        description="Validate and resolve directory path without launching Windows Explorer.",
    )


class OpenFolderTool(BaseTool):
    """Safe directory navigation tool for launching Windows Explorer in approved folders."""

    def __init__(self, default_dry_run: bool = False):
        self._default_dry_run = default_dry_run

    @property
    def name(self) -> str:
        return "open_folder"

    @property
    def description(self) -> str:
        return (
            "Open an approved user directory (such as Downloads, Documents, Desktop, or Project folder) "
            "in Windows Explorer."
        )

    @property
    def required_permission(self) -> PermissionLevel:
        return PermissionLevel.SAFE_EXECUTE

    @property
    def input_schema(self) -> Type[BaseModel]:
        return OpenFolderInput

    def execute(self, params: OpenFolderInput) -> ToolResult:
        raw_target = params.folder_path.strip()
        if not raw_target:
            return ToolResult.fail("Folder path cannot be empty.")

        # 1. Check for known natural language alias
        resolved_known = PathValidator.resolve_known_directory(raw_target)
        if resolved_known:
            target_path = resolved_known
        else:
            target_path = Path(raw_target)

        # 2. Validate against system directories and path traversal
        is_safe, validated_path, failure_reason = PathValidator.validate_safe_path(
            target_path=target_path,
            allow_create=False,
        )

        if not is_safe:
            logger.warning(
                f"Directory navigation rejected: {failure_reason}",
                event="folder_navigation_rejected",
                target=raw_target,
            )
            return ToolResult.fail(f"Cannot open directory: {failure_reason}")

        if not validated_path.is_dir():
            return ToolResult.fail(f"Target path '{validated_path}' is not a directory.")

        # Dry run / testing mode
        if params.dry_run or self._default_dry_run:
            return ToolResult.ok(
                data={
                    "folder_path": str(validated_path),
                    "status": "opened",
                    "dry_run": True,
                },
                message=f"Directory '{validated_path}' validated and ready (dry run).",
            )

        # Launch Windows Explorer
        try:
            if sys.platform == "win32":
                os.startfile(str(validated_path))
            else:
                subprocess.Popen(["explorer.exe", str(validated_path)])

            logger.info(f"Opened directory '{validated_path}' in Explorer", event="folder_opened")
            return ToolResult.ok(
                data={
                    "folder_path": str(validated_path),
                    "status": "opened",
                },
                message=f"Opened '{validated_path.name}' folder in Windows Explorer.",
            )
        except Exception as e:
            logger.error(f"Failed opening folder in Explorer: {e}", event="folder_open_error")
            return ToolResult.fail(f"Could not open folder '{validated_path}': {e}")


# Backward-compatible alias
DirectoryNavigationTool = OpenFolderTool
