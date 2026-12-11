"""Safe file and folder creation tools with containment and overwrite protection.

Enforces strict path validation, prevents traversal attacks, prevents silent overwrites,
and disallows creation of executable or malicious script files.
"""

import os
from pathlib import Path
from typing import Optional, Type
from pydantic import BaseModel, Field

from app.logging import get_logger
from app.security.path_validator import PathValidator
from app.security.permissions import PermissionLevel
from app.tools.base import BaseTool, ToolResult

logger = get_logger("tools.file_ops")


# --- Folder Creation ---

class CreateFolderInput(BaseModel):
    """Input parameters for CreateFolderTool."""
    folder_name: str = Field(
        ...,
        description="Name or relative path of the folder to create (e.g. 'JARVIS', 'Projects/AI').",
    )
    parent_directory: Optional[str] = Field(
        default=None,
        description="Optional parent directory (e.g. 'desktop', 'documents', 'project'). Defaults to Desktop.",
    )
    dry_run: bool = Field(
        default=False,
        description="Simulate folder creation without writing to disk.",
    )


class CreateFolderTool(BaseTool):
    """Safely creates a new folder within approved user directories."""

    @property
    def name(self) -> str:
        return "create_folder"

    @property
    def description(self) -> str:
        return (
            "Create a new folder in an approved user directory (Desktop, Documents, or Project). "
            "Requires user confirmation."
        )

    @property
    def required_permission(self) -> PermissionLevel:
        return PermissionLevel.CONFIRM_REQUIRED

    @property
    def input_schema(self) -> Type[BaseModel]:
        return CreateFolderInput

    def execute(self, params: CreateFolderInput) -> ToolResult:
        folder_name = params.folder_name.strip()
        if not folder_name:
            return ToolResult.fail("Folder name cannot be empty.")

        # Determine parent root
        if params.parent_directory:
            resolved_parent = PathValidator.resolve_known_directory(params.parent_directory)
            if not resolved_parent:
                resolved_parent = Path(params.parent_directory)
        else:
            # Default to Desktop for user convenience
            resolved_parent = Path.home() / "Desktop"

        target_path = resolved_parent / folder_name

        # Validate path
        is_safe, validated_path, failure_reason = PathValidator.validate_safe_path(
            target_path=target_path,
            allow_create=True,
        )

        if not is_safe:
            logger.warning(
                f"Folder creation blocked by path security: {failure_reason}",
                event="folder_create_blocked",
                target=str(target_path),
            )
            return ToolResult.fail(f"Folder creation denied: {failure_reason}")

        # Check if folder already exists
        if validated_path.exists():
            if validated_path.is_dir():
                return ToolResult.ok(
                    data={"folder_path": str(validated_path), "already_existed": True},
                    message=f"Folder '{validated_path.name}' already exists at '{validated_path}'.",
                )
            else:
                return ToolResult.fail(
                    f"A file with the name '{validated_path.name}' already exists at this location."
                )

        if params.dry_run:
            return ToolResult.ok(
                data={"folder_path": str(validated_path), "dry_run": True},
                message=f"Folder '{validated_path.name}' validated for creation (dry run).",
            )

        try:
            validated_path.mkdir(parents=True, exist_ok=False)
            logger.info(f"Created folder '{validated_path}'", event="folder_created")
            return ToolResult.ok(
                data={
                    "folder_path": str(validated_path),
                    "folder_name": validated_path.name,
                    "created": True,
                },
                message=f"Folder '{validated_path.name}' created successfully at '{validated_path}'.",
            )
        except Exception as e:
            logger.error(f"Failed to create folder '{validated_path}': {e}", event="folder_create_error")
            return ToolResult.fail(f"Failed to create folder: {e}")


# --- File Creation ---

class CreateFileInput(BaseModel):
    """Input parameters for CreateFileTool."""
    filename: str = Field(
        ...,
        description="Name of the file to create (e.g. 'notes.txt', 'todo.md', 'summary.json').",
    )
    content: str = Field(
        default="",
        description="Initial text content to write into the file.",
    )
    parent_directory: Optional[str] = Field(
        default=None,
        description="Optional parent directory (e.g. 'desktop', 'documents', 'project'). Defaults to Desktop.",
    )
    overwrite: bool = Field(
        default=False,
        description="Whether to overwrite an existing file. If False and file exists, operation fails safely.",
    )
    dry_run: bool = Field(
        default=False,
        description="Simulate file creation without writing to disk.",
    )


class CreateFileTool(BaseTool):
    """Safely creates a new text/document file within approved user directories."""

    @property
    def name(self) -> str:
        return "create_file"

    @property
    def description(self) -> str:
        return (
            "Create a new text or document file in an approved directory. "
            "Requires user confirmation. Executables/scripts are strictly blocked."
        )

    @property
    def required_permission(self) -> PermissionLevel:
        return PermissionLevel.CONFIRM_REQUIRED

    @property
    def input_schema(self) -> Type[BaseModel]:
        return CreateFileInput

    def execute(self, params: CreateFileInput) -> ToolResult:
        filename = params.filename.strip()
        if not filename:
            return ToolResult.fail("Filename cannot be empty.")

        # Determine parent root
        if params.parent_directory:
            resolved_parent = PathValidator.resolve_known_directory(params.parent_directory)
            if not resolved_parent:
                resolved_parent = Path(params.parent_directory)
        else:
            resolved_parent = Path.home() / "Desktop"

        target_path = resolved_parent / filename

        # Validate path and extension
        is_safe, validated_path, failure_reason = PathValidator.validate_safe_path(
            target_path=target_path,
            allow_create=True,
            require_safe_extension=True,
        )

        if not is_safe:
            logger.warning(
                f"File creation blocked by security policy: {failure_reason}",
                event="file_create_blocked",
                target=str(target_path),
            )
            return ToolResult.fail(f"File creation denied: {failure_reason}")

        # Check existing file to prevent silent overwrite
        if validated_path.exists():
            if not params.overwrite:
                return ToolResult.fail(
                    f"File '{validated_path.name}' already exists at '{validated_path}'. "
                    f"Overwrite was not confirmed (set overwrite=True to replace)."
                )

        if params.dry_run:
            return ToolResult.ok(
                data={
                    "file_path": str(validated_path),
                    "filename": validated_path.name,
                    "bytes": len(params.content.encode("utf-8")),
                    "dry_run": True,
                },
                message=f"File '{validated_path.name}' validated for creation (dry run).",
            )

        try:
            validated_path.parent.mkdir(parents=True, exist_ok=True)
            validated_path.write_text(params.content, encoding="utf-8")
            file_size = validated_path.stat().st_size
            logger.info(f"Created file '{validated_path}' ({file_size} bytes)", event="file_created")
            return ToolResult.ok(
                data={
                    "file_path": str(validated_path),
                    "filename": validated_path.name,
                    "size_bytes": file_size,
                    "created": True,
                },
                message=f"File '{validated_path.name}' created successfully ({file_size} bytes).",
            )
        except Exception as e:
            logger.error(f"Failed writing file '{validated_path}': {e}", event="file_write_error")
            return ToolResult.fail(f"Failed to write file: {e}")
