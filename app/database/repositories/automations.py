"""Repository for automations, scheduled rules, and execution history."""

import json
from datetime import datetime, timezone
from typing import Any, Optional
import uuid

from app.database.repositories.base import BaseRepository


class AutomationRepository(BaseRepository):
    """Manages automation rules, schedules, trigger configs, and execution logs."""

    def create_automation(
        self,
        name: str,
        trigger_type: str,
        description: str = "",
        trigger_config: Optional[dict[str, Any]] = None,
        condition_config: Optional[dict[str, Any]] = None,
        action_config: Optional[dict[str, Any]] = None,
        cron_expression: Optional[str] = None,
        enabled: bool = True,
        next_run_at: Optional[str] = None,
    ) -> str:
        auto_id = str(uuid.uuid4())
        now = datetime.now(timezone.utc).isoformat()

        trig_json = json.dumps(trigger_config or {})
        cond_json = json.dumps(condition_config or {})
        act_json = json.dumps(action_config or {})

        with self.db_manager.transaction() as conn:
            conn.execute(
                """
                INSERT INTO automations (
                    id, name, description, trigger_type, cron_expression,
                    enabled, trigger_config_json, condition_config_json,
                    action_config_json, next_run_at, run_count, created_at, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?, ?);
                """,
                (
                    auto_id,
                    name,
                    description,
                    trigger_type,
                    cron_expression,
                    1 if enabled else 0,
                    trig_json,
                    cond_json,
                    act_json,
                    next_run_at,
                    now,
                    now,
                ),
            )
        return auto_id

    def get_automation(self, automation_id: str) -> Optional[dict[str, Any]]:
        conn = self.connection
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM automations WHERE id = ?;", (automation_id,))
        row = cursor.fetchone()
        if not row:
            return None
        return self._row_to_dict(row)

    def get_automation_by_name(self, name: str) -> Optional[dict[str, Any]]:
        conn = self.connection
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM automations WHERE name = ?;", (name,))
        row = cursor.fetchone()
        if not row:
            return None
        return self._row_to_dict(row)

    def update_automation(
        self,
        automation_id: str,
        name: Optional[str] = None,
        description: Optional[str] = None,
        trigger_type: Optional[str] = None,
        cron_expression: Optional[str] = None,
        enabled: Optional[bool] = None,
        trigger_config: Optional[dict[str, Any]] = None,
        condition_config: Optional[dict[str, Any]] = None,
        action_config: Optional[dict[str, Any]] = None,
        next_run_at: Optional[str] = None,
    ) -> bool:
        now = datetime.now(timezone.utc).isoformat()
        fields: list[str] = ["updated_at = ?"]
        params: list[Any] = [now]

        if name is not None:
            fields.append("name = ?")
            params.append(name)
        if description is not None:
            fields.append("description = ?")
            params.append(description)
        if trigger_type is not None:
            fields.append("trigger_type = ?")
            params.append(trigger_type)
        if cron_expression is not None:
            fields.append("cron_expression = ?")
            params.append(cron_expression)
        if enabled is not None:
            fields.append("enabled = ?")
            params.append(1 if enabled else 0)
        if trigger_config is not None:
            fields.append("trigger_config_json = ?")
            params.append(json.dumps(trigger_config))
        if condition_config is not None:
            fields.append("condition_config_json = ?")
            params.append(json.dumps(condition_config))
        if action_config is not None:
            fields.append("action_config_json = ?")
            params.append(json.dumps(action_config))
        if next_run_at is not None:
            fields.append("next_run_at = ?")
            params.append(next_run_at)

        params.append(automation_id)
        query = f"UPDATE automations SET {', '.join(fields)} WHERE id = ?;"

        with self.db_manager.transaction() as conn:
            cursor = conn.execute(query, tuple(params))
            return cursor.rowcount > 0

    def set_enabled(self, automation_id: str, enabled: bool) -> bool:
        now = datetime.now(timezone.utc).isoformat()
        with self.db_manager.transaction() as conn:
            cursor = conn.execute(
                "UPDATE automations SET enabled = ?, updated_at = ? WHERE id = ?;",
                (1 if enabled else 0, now, automation_id),
            )
            return cursor.rowcount > 0

    def record_run(
        self,
        automation_id: str,
        last_run_at: str,
        next_run_at: Optional[str] = None,
    ) -> bool:
        now = datetime.now(timezone.utc).isoformat()
        with self.db_manager.transaction() as conn:
            cursor = conn.execute(
                """
                UPDATE automations
                SET last_run_at = ?, next_run_at = ?, run_count = run_count + 1, updated_at = ?
                WHERE id = ?;
                """,
                (last_run_at, next_run_at, now, automation_id),
            )
            return cursor.rowcount > 0

    def delete_automation(self, automation_id: str) -> bool:
        with self.db_manager.transaction() as conn:
            cursor = conn.execute("DELETE FROM automations WHERE id = ?;", (automation_id,))
            return cursor.rowcount > 0

    def list_automations(self, enabled_only: bool = False, limit: int = 100) -> list[dict[str, Any]]:
        conn = self.connection
        cursor = conn.cursor()
        if enabled_only:
            cursor.execute("SELECT * FROM automations WHERE enabled = 1 ORDER BY created_at ASC LIMIT ?;", (limit,))
        else:
            cursor.execute("SELECT * FROM automations ORDER BY created_at ASC LIMIT ?;", (limit,))

        return [self._row_to_dict(row) for row in cursor.fetchall()]

    def record_execution(
        self,
        automation_id: str,
        triggered_at: str,
        completed_at: Optional[str],
        status: str,
        action_result: Optional[dict[str, Any]] = None,
        error: Optional[str] = None,
    ) -> str:
        exec_id = str(uuid.uuid4())
        res_json = json.dumps(action_result or {})

        with self.db_manager.transaction() as conn:
            conn.execute(
                """
                INSERT INTO automation_executions (
                    id, automation_id, triggered_at, completed_at, status, action_result_json, error
                )
                VALUES (?, ?, ?, ?, ?, ?, ?);
                """,
                (exec_id, automation_id, triggered_at, completed_at, status, res_json, error),
            )
        return exec_id

    def list_executions(
        self,
        automation_id: Optional[str] = None,
        limit: int = 50,
    ) -> list[dict[str, Any]]:
        conn = self.connection
        cursor = conn.cursor()

        if automation_id:
            cursor.execute(
                "SELECT * FROM automation_executions WHERE automation_id = ? ORDER BY triggered_at DESC LIMIT ?;",
                (automation_id, limit),
            )
        else:
            cursor.execute(
                "SELECT * FROM automation_executions ORDER BY triggered_at DESC LIMIT ?;",
                (limit,),
            )

        results = []
        for row in cursor.fetchall():
            res = {}
            try:
                if "action_result_json" in row.keys() and row["action_result_json"]:
                    res = json.loads(row["action_result_json"])
            except Exception:
                pass
            results.append({
                "id": row["id"],
                "automation_id": row["automation_id"],
                "triggered_at": row["triggered_at"],
                "completed_at": row["completed_at"],
                "status": row["status"],
                "action_result": res,
                "error": row["error"],
            })
        return results

    def _row_to_dict(self, row: Any) -> dict[str, Any]:
        def parse_json(val: Any) -> dict:
            if not val:
                return {}
            try:
                return json.loads(val)
            except Exception:
                return {}

        return {
            "id": row["id"],
            "name": row["name"],
            "description": row["description"] if "description" in row.keys() else "",
            "trigger_type": row["trigger_type"],
            "cron_expression": row["cron_expression"],
            "enabled": bool(row["enabled"]),
            "trigger_config": parse_json(row["trigger_config_json"] if "trigger_config_json" in row.keys() else None),
            "condition_config": parse_json(row["condition_config_json"] if "condition_config_json" in row.keys() else None),
            "action_config": parse_json(row["action_config_json"] if "action_config_json" in row.keys() else None),
            "last_run_at": row["last_run_at"] if "last_run_at" in row.keys() else None,
            "next_run_at": row["next_run_at"] if "next_run_at" in row.keys() else None,
            "run_count": row["run_count"] if "run_count" in row.keys() else 0,
            "created_at": row["created_at"],
            "updated_at": row["updated_at"] if "updated_at" in row.keys() else row["created_at"],
        }
