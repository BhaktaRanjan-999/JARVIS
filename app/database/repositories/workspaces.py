"""Repository for persistent developer workspaces, code patches, and test runs."""

from datetime import datetime, timezone
import json
from typing import Any, Optional
import uuid

from app.database.repositories.base import BaseRepository


class WorkspaceRepository(BaseRepository):
    """Manages database persistence for developer workspaces, patches, and test runs."""

    def create_or_update_workspace(
        self,
        name: str,
        root_path: str,
        project_type: str,
        allowed_paths: Optional[list[str]] = None,
        config: Optional[dict[str, Any]] = None,
        workspace_id: Optional[str] = None,
    ) -> dict[str, Any]:
        """Insert or update a workspace configuration."""
        existing = self.get_by_path(root_path)
        now_str = datetime.now(timezone.utc).isoformat()
        allowed_paths_json = json.dumps(allowed_paths or [])
        config_json = json.dumps(config or {})

        if existing:
            wid = existing["id"]
            with self.db_manager.transaction() as conn:
                conn.execute(
                    """
                    UPDATE workspaces
                    SET name = ?, project_type = ?, allowed_paths_json = ?, config_json = ?,
                        last_opened_at = ?, updated_at = ?
                    WHERE id = ?;
                    """,
                    (name, project_type, allowed_paths_json, config_json, now_str, now_str, wid),
                )
            return self.get_by_id(wid) or {}

        wid = workspace_id or str(uuid.uuid4())
        with self.db_manager.transaction() as conn:
            conn.execute(
                """
                INSERT INTO workspaces (id, name, root_path, project_type, allowed_paths_json, config_json, last_opened_at, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?);
                """,
                (wid, name, root_path, project_type, allowed_paths_json, config_json, now_str, now_str, now_str),
            )
        return self.get_by_id(wid) or {}

    def get_by_id(self, workspace_id: str) -> Optional[dict[str, Any]]:
        conn = self.connection
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM workspaces WHERE id = ?;", (workspace_id,))
        row = cursor.fetchone()
        if not row:
            return None
        return self._row_to_workspace(row)

    def get_by_path(self, root_path: str) -> Optional[dict[str, Any]]:
        conn = self.connection
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM workspaces WHERE root_path = ?;", (root_path,))
        row = cursor.fetchone()
        if not row:
            return None
        return self._row_to_workspace(row)

    def list_workspaces(self) -> list[dict[str, Any]]:
        conn = self.connection
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM workspaces ORDER BY last_opened_at DESC, created_at DESC;")
        return [self._row_to_workspace(r) for r in cursor.fetchall()]

    def update_last_opened(self, workspace_id: str) -> None:
        now_str = datetime.now(timezone.utc).isoformat()
        with self.db_manager.transaction() as conn:
            conn.execute(
                "UPDATE workspaces SET last_opened_at = ?, updated_at = ? WHERE id = ?;",
                (now_str, now_str, workspace_id),
            )

    def delete_workspace(self, workspace_id: str) -> bool:
        with self.db_manager.transaction() as conn:
            cursor = conn.execute("DELETE FROM workspaces WHERE id = ?;", (workspace_id,))
            return cursor.rowcount > 0

    # -------------------------------------------------------------------------
    # Code Patches
    # -------------------------------------------------------------------------
    def save_patch(
        self,
        workspace_id: str,
        file_path: str,
        diff_content: str,
        backup_path: Optional[str] = None,
        status: str = "preview",
        patch_id: Optional[str] = None,
    ) -> str:
        pid = patch_id or str(uuid.uuid4())
        now_str = datetime.now(timezone.utc).isoformat()
        with self.db_manager.transaction() as conn:
            conn.execute(
                """
                INSERT INTO code_patches (id, workspace_id, file_path, diff_content, backup_path, status, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?);
                """,
                (pid, workspace_id, file_path, diff_content, backup_path, status, now_str),
            )
        return pid

    def update_patch_status(self, patch_id: str, status: str) -> bool:
        now_str = datetime.now(timezone.utc).isoformat()
        applied_at = now_str if status == "applied" else None
        with self.db_manager.transaction() as conn:
            cursor = conn.execute(
                "UPDATE code_patches SET status = ?, applied_at = COALESCE(?, applied_at) WHERE id = ?;",
                (status, applied_at, patch_id),
            )
            return cursor.rowcount > 0

    def get_patch(self, patch_id: str) -> Optional[dict[str, Any]]:
        conn = self.connection
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM code_patches WHERE id = ?;", (patch_id,))
        row = cursor.fetchone()
        if not row:
            return None
        return dict(row)

    def list_patches(self, workspace_id: str, limit: int = 50) -> list[dict[str, Any]]:
        conn = self.connection
        cursor = conn.cursor()
        cursor.execute(
            "SELECT * FROM code_patches WHERE workspace_id = ? ORDER BY created_at DESC LIMIT ?;",
            (workspace_id, limit),
        )
        return [dict(r) for r in cursor.fetchall()]

    # -------------------------------------------------------------------------
    # Test Runs
    # -------------------------------------------------------------------------
    def record_test_run(
        self,
        workspace_id: str,
        command: str,
        exit_code: int,
        passed_count: int = 0,
        failed_count: int = 0,
        error_count: int = 0,
        duration_seconds: float = 0.0,
        stdout: str = "",
        stderr: str = "",
        test_run_id: Optional[str] = None,
    ) -> str:
        tr_id = test_run_id or str(uuid.uuid4())
        now_str = datetime.now(timezone.utc).isoformat()
        with self.db_manager.transaction() as conn:
            conn.execute(
                """
                INSERT INTO test_runs (id, workspace_id, command, exit_code, passed_count, failed_count, error_count, duration_seconds, stdout, stderr, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                """,
                (tr_id, workspace_id, command, exit_code, passed_count, failed_count, error_count, duration_seconds, stdout, stderr, now_str),
            )
        return tr_id

    def list_test_runs(self, workspace_id: str, limit: int = 20) -> list[dict[str, Any]]:
        conn = self.connection
        cursor = conn.cursor()
        cursor.execute(
            "SELECT * FROM test_runs WHERE workspace_id = ? ORDER BY created_at DESC LIMIT ?;",
            (workspace_id, limit),
        )
        return [dict(r) for r in cursor.fetchall()]

    def _row_to_workspace(self, row: Any) -> dict[str, Any]:
        data = dict(row)
        try:
            data["allowed_paths"] = json.loads(data.get("allowed_paths_json") or "[]")
        except Exception:
            data["allowed_paths"] = []
        try:
            data["config"] = json.loads(data.get("config_json") or "{}")
        except Exception:
            data["config"] = {}
        return data
