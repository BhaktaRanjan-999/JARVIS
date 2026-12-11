"""Controlled code editing, unified diff preview generation, and safe patch recovery."""

from datetime import datetime, timezone
import difflib
import os
from pathlib import Path
import shutil
from typing import Optional
import uuid

from app.developer.models import CodePatch
from app.developer.workspace import WorkspaceManager
from app.logging import get_logger
from app.security.path_validator import PathValidator

logger = get_logger("developer.code_editor")


class CodeEditor:
    """Performs validated source code edits with unified diff previews and automated backup rollbacks."""

    def __init__(self, workspace_manager: WorkspaceManager):
        self.workspace_manager = workspace_manager

    def generate_diff(
        self,
        file_path: str | Path,
        new_content: str,
    ) -> CodePatch:
        """Generate a unified diff preview for proposed file changes without modifying the file."""
        resolved = self.workspace_manager.validate_and_resolve_path(file_path)
        rel_posix = resolved.relative_to(self.workspace_manager.active_workspace.root_path).as_posix()

        original_content = ""
        if resolved.exists():
            with open(resolved, "r", encoding="utf-8", errors="replace") as f:
                original_content = f.read()

        orig_lines = original_content.splitlines(keepends=True)
        new_lines = new_content.splitlines(keepends=True)

        diff_lines = list(
            difflib.unified_diff(
                orig_lines,
                new_lines,
                fromfile=f"a/{rel_posix}",
                tofile=f"b/{rel_posix}",
                lineterm="",
            )
        )
        diff_text = "\n".join(diff_lines)

        patch_id = str(uuid.uuid4())
        return CodePatch(
            id=patch_id,
            workspace_id=self.workspace_manager.active_workspace.id,
            file_path=str(resolved),
            original_content=original_content,
            modified_content=new_content,
            diff=diff_text,
            status="preview",
            created_at=datetime.now(timezone.utc).isoformat(),
        )

    def apply_patch(self, patch: CodePatch) -> CodePatch:
        """Apply a prepared CodePatch after creating a persistent recovery backup."""
        resolved = self.workspace_manager.validate_and_resolve_path(patch.file_path)

        # 1. Create backup copy before modification
        backup_path = None
        if resolved.exists():
            backup_dir = self.workspace_manager.active_workspace.root_path / ".jarvis" / "backups"
            backup_dir.mkdir(parents=True, exist_ok=True)
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            backup_file = backup_dir / f"{resolved.name}_{timestamp}_{patch.id[:8]}.bak"
            shutil.copy2(resolved, backup_file)
            backup_path = str(backup_file)
            patch.backup_path = backup_path

        # 2. Write modified content
        resolved.parent.mkdir(parents=True, exist_ok=True)
        with open(resolved, "w", encoding="utf-8") as f:
            f.write(patch.modified_content)

        patch.status = "applied"

        # Record in repository if available
        if self.workspace_manager.repository:
            self.workspace_manager.repository.save_patch(
                workspace_id=patch.workspace_id,
                file_path=patch.file_path,
                diff_content=patch.diff,
                backup_path=backup_path,
                status="applied",
                patch_id=patch.id,
            )

        logger.info(f"Applied patch '{patch.id}' to '{resolved}'", event="patch_applied")
        return patch

    def modify_snippet(
        self,
        file_path: str | Path,
        target_snippet: str,
        replacement_snippet: str,
    ) -> CodePatch:
        """Perform a targeted snippet replacement and return a diff preview."""
        resolved = self.workspace_manager.validate_and_resolve_path(file_path)
        if not resolved.is_file():
            raise FileNotFoundError(f"Source file not found: {file_path}")

        with open(resolved, "r", encoding="utf-8", errors="replace") as f:
            original = f.read()

        if target_snippet not in original:
            raise ValueError(f"Target snippet not found in '{resolved.name}'")

        modified = original.replace(target_snippet, replacement_snippet, 1)
        return self.generate_diff(file_path, modified)

    def create_file(self, file_path: str | Path, content: str) -> CodePatch:
        """Create a new file in the workspace with unified diff preview and backup."""
        resolved = self.workspace_manager.validate_and_resolve_path(file_path)

        # Check file extension safety
        ext = resolved.suffix.lower()
        if ext in PathValidator.DISALLOWED_EXTENSIONS:
            raise PermissionError(f"Creating executable or binary files ({ext}) is strictly prohibited.")

        patch = self.generate_diff(file_path, content)
        return self.apply_patch(patch)

    def revert_patch(self, patch: CodePatch) -> bool:
        """Revert an applied patch using its recovery backup or original content."""
        resolved = self.workspace_manager.validate_and_resolve_path(patch.file_path)

        if patch.backup_path and os.path.isfile(patch.backup_path):
            shutil.copy2(patch.backup_path, resolved)
        else:
            # Fallback to writing original_content
            with open(resolved, "w", encoding="utf-8") as f:
                f.write(patch.original_content)

        patch.status = "reverted"
        if self.workspace_manager.repository:
            self.workspace_manager.repository.update_patch_status(patch.id, "reverted")

        logger.info(f"Reverted patch '{patch.id}' on '{resolved}'", event="patch_reverted")
        return True
