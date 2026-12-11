"""Builtin tools for creating, listing, and restoring user data backups."""

from pathlib import Path
from typing import Optional
from pydantic import BaseModel, Field

from app.logging import get_logger
from app.security.permissions import PermissionLevel
from app.system.backup import BackupManager
from app.tools.base import BaseTool, ToolResult

logger = get_logger("tools.backup")


class CreateBackupInput(BaseModel):
    """Input parameters for create_backup tool."""
    target_path: Optional[str] = Field(
        default=None,
        description="Optional custom destination path for the backup zip archive (defaults to data/backups/)",
    )


class CreateBackupTool(BaseTool):
    """Safely snapshot SQLite database, automations, and configurations to an integrity-verified archive."""

    def __init__(self, backup_manager: Optional[BackupManager] = None):
        self.backup_manager = backup_manager or BackupManager()

    @property
    def name(self) -> str:
        return "create_backup"

    @property
    def description(self) -> str:
        return (
            "Create a point-in-time backup archive of user data (database, memory, automations, configs) "
            "with SHA-256 integrity validation. Strictly excludes passwords and API keys."
        )

    @property
    def required_permission(self) -> PermissionLevel:
        return PermissionLevel.SAFE_EXECUTE

    @property
    def input_schema(self):
        return CreateBackupInput

    def execute(self, params: CreateBackupInput) -> ToolResult:
        try:
            custom_path = Path(params.target_path) if params.target_path else None
            archive = self.backup_manager.create_backup(target_path=custom_path)
            return ToolResult.ok(
                data={
                    "backup_file": str(archive),
                    "filename": archive.name,
                    "size_bytes": archive.stat().st_size,
                    "message": f"Backup successfully created at '{archive.name}'.",
                }
            )
        except Exception as e:
            logger.error(f"Failed to create backup: {e}", event="create_backup_failed", exc_info=True)
            return ToolResult.fail(f"Failed to create backup: {str(e)}")


class RestoreBackupInput(BaseModel):
    """Input parameters for restore_backup tool."""
    backup_path: str = Field(
        description="Path to the backup zip archive to restore",
    )


class RestoreBackupTool(BaseTool):
    """Restore user data from an integrity-verified archive. Requires explicit confirmation."""

    def __init__(self, backup_manager: Optional[BackupManager] = None):
        self.backup_manager = backup_manager or BackupManager()

    @property
    def name(self) -> str:
        return "restore_backup"

    @property
    def description(self) -> str:
        return (
            "Restore user data from a verified backup archive. "
            "Validates SHA-256 checksums and version compatibility before restoring. Requires confirmation."
        )

    @property
    def required_permission(self) -> PermissionLevel:
        return PermissionLevel.CONFIRM_REQUIRED

    @property
    def input_schema(self):
        return RestoreBackupInput

    def execute(self, params: RestoreBackupInput) -> ToolResult:
        try:
            path = Path(params.backup_path)
            res = self.backup_manager.restore_backup(backup_path=path)
            return ToolResult.ok(
                data={
                    "restored_files": res["restored_files"],
                    "backup_version": res["backup_version"],
                    "message": f"Successfully restored {len(res['restored_files'])} file(s) from backup.",
                }
            )
        except Exception as e:
            logger.error(f"Failed to restore backup: {e}", event="restore_backup_failed", exc_info=True)
            return ToolResult.fail(f"Failed to restore backup: {str(e)}")
