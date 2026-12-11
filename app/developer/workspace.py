"""Workspace management and strict filesystem boundary containment for developer operations."""

import os
from pathlib import Path
from typing import Any, Optional

from app.database.repositories.workspaces import WorkspaceRepository
from app.developer.models import ProjectType, Workspace
from app.developer.secrets import SecretProtector
from app.logging import get_logger
from app.security.path_validator import PathValidator

logger = get_logger("developer.workspace")


class WorkspaceSecurityError(PermissionError):
    """Raised when an operation violates workspace containment boundaries."""
    pass


class WorkspaceManager:
    """Manages active developer workspaces and strictly enforces path containment."""

    def __init__(
        self,
        repository: Optional[WorkspaceRepository] = None,
        secret_protector: Optional[SecretProtector] = None,
    ):
        self.repository = repository
        self.secret_protector = secret_protector or SecretProtector()
        self.active_workspace: Optional[Workspace] = None

    def open_workspace(
        self,
        root_path: str | Path,
        name: Optional[str] = None,
        project_type: ProjectType = ProjectType.UNKNOWN,
        allowed_paths: Optional[list[str | Path]] = None,
        config: Optional[dict[str, Any]] = None,
    ) -> Workspace:
        """Open or register a workspace directory."""
        resolved_root = Path(root_path).resolve()

        if not resolved_root.exists():
            raise FileNotFoundError(f"Project root directory does not exist: {resolved_root}")
        if not resolved_root.is_dir():
            raise NotADirectoryError(f"Project root must be a directory: {resolved_root}")

        # Check against forbidden system roots (e.g. C:\Windows, C:\Program Files)
        root_str = str(resolved_root).lower()
        for forbidden in PathValidator.get_forbidden_system_roots():
            if root_str == forbidden.lower() or root_str.startswith(forbidden.lower() + "\\"):
                raise WorkspaceSecurityError(
                    f"Directory '{resolved_root}' is a critical Windows system directory and cannot be used as a project workspace."
                )

        ws_name = name or resolved_root.name
        parsed_allowed = [resolved_root]
        if allowed_paths:
            for p in allowed_paths:
                parsed_p = Path(p).resolve()
                if parsed_p.exists():
                    parsed_allowed.append(parsed_p)

        workspace = Workspace(
            id=str(resolved_root),
            name=ws_name,
            root_path=resolved_root,
            project_type=project_type,
            allowed_paths=parsed_allowed,
            config=config or {},
        )

        # Persist in DB if repository available
        if self.repository:
            db_record = self.repository.create_or_update_workspace(
                name=ws_name,
                root_path=str(resolved_root),
                project_type=project_type.value,
                allowed_paths=[str(p) for p in parsed_allowed],
                config=config,
            )
            workspace.id = db_record.get("id", str(resolved_root))
            workspace.last_opened_at = db_record.get("last_opened_at")
            workspace.created_at = db_record.get("created_at")
            workspace.updated_at = db_record.get("updated_at")

        self.active_workspace = workspace
        logger.info(f"Opened workspace '{workspace.name}' at '{workspace.root_path}'", event="workspace_opened")
        return workspace

    def get_active_workspace(self) -> Optional[Workspace]:
        return self.active_workspace

    def set_active_workspace(self, workspace: Workspace) -> None:
        self.active_workspace = workspace
        if self.repository:
            self.repository.update_last_opened(workspace.id)

    def list_workspaces(self) -> list[Workspace]:
        if not self.repository:
            return [self.active_workspace] if self.active_workspace else []

        records = self.repository.list_workspaces()
        results = []
        for r in records:
            ws = Workspace(
                id=r["id"],
                name=r["name"],
                root_path=Path(r["root_path"]),
                project_type=ProjectType(r.get("project_type", "unknown")),
                allowed_paths=[Path(p) for p in r.get("allowed_paths", [])],
                config=r.get("config", {}),
                last_opened_at=r.get("last_opened_at"),
                created_at=r.get("created_at"),
                updated_at=r.get("updated_at"),
            )
            results.append(ws)
        return results

    def validate_and_resolve_path(self, target_path: str | Path) -> Path:
        """Resolve path and verify strict containment within the active workspace."""
        if not self.active_workspace:
            raise WorkspaceSecurityError("No active project workspace selected. Please open a workspace first.")

        # If path is relative, resolve it relative to active workspace root
        p = Path(target_path)
        if not p.is_absolute():
            resolved = (self.active_workspace.root_path / p).resolve()
        else:
            resolved = p.resolve()

        # Check containment against workspace root and allowed directories
        is_contained = False
        for allowed_root in self.active_workspace.allowed_paths:
            try:
                resolved.relative_to(allowed_root.resolve())
                is_contained = True
                break
            except ValueError:
                continue

        if not is_contained:
            logger.warning(
                f"Path traversal or boundary violation: '{target_path}' resolves to '{resolved}', "
                f"outside workspace root '{self.active_workspace.root_path}'",
                event="workspace_boundary_violation",
            )
            raise WorkspaceSecurityError(
                f"Path '{target_path}' is outside the approved workspace boundaries: '{self.active_workspace.root_path}'"
            )

        # Enforce secret protection
        self.secret_protector.validate_file_access(resolved)

        return resolved
