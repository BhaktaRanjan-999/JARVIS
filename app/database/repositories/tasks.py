import json
from datetime import datetime, timezone
from typing import Any, Optional
import uuid

from app.database.repositories.base import BaseRepository


class TaskRepository(BaseRepository):
    """Manages tasks, statuses, priorities, deadlines, and recurrence."""

    def create_task(
        self,
        title: str,
        priority: int = 1,
        due_date: Optional[str] = None,
        description: str = "",
        recurrence: Optional[str] = None,
        source: str = "user",
        metadata: Optional[dict[str, Any]] = None,
    ) -> str:
        task_id = str(uuid.uuid4())
        now = datetime.now(timezone.utc).isoformat()
        meta_json = json.dumps(metadata or {})

        with self.db_manager.transaction() as conn:
            conn.execute(
                """
                INSERT INTO tasks (
                    id, title, status, priority, due_date, description,
                    recurrence, source, metadata_json, created_at, updated_at
                )
                VALUES (?, ?, 'pending', ?, ?, ?, ?, ?, ?, ?, ?);
                """,
                (task_id, title, priority, due_date, description, recurrence, source, meta_json, now, now),
            )
        return task_id

    def get_task(self, task_id: str) -> Optional[dict[str, Any]]:
        conn = self.connection
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM tasks WHERE id = ?;", (task_id,))
        row = cursor.fetchone()
        if not row:
            return None
        return self._row_to_dict(row)

    def update_task_status(self, task_id: str, status: str, completion_date: Optional[str] = None) -> bool:
        now = datetime.now(timezone.utc).isoformat()
        if status.lower() == "completed" and not completion_date:
            completion_date = now

        with self.db_manager.transaction() as conn:
            cursor = conn.execute(
                "UPDATE tasks SET status = ?, completion_date = ?, updated_at = ? WHERE id = ?;",
                (status.lower(), completion_date, now, task_id),
            )
            return cursor.rowcount > 0

    def update_task(
        self,
        task_id: str,
        title: Optional[str] = None,
        description: Optional[str] = None,
        priority: Optional[int] = None,
        due_date: Optional[str] = None,
        recurrence: Optional[str] = None,
        status: Optional[str] = None,
        metadata: Optional[dict[str, Any]] = None,
    ) -> bool:
        now = datetime.now(timezone.utc).isoformat()
        fields: list[str] = ["updated_at = ?"]
        params: list[Any] = [now]

        if title is not None:
            fields.append("title = ?")
            params.append(title)
        if description is not None:
            fields.append("description = ?")
            params.append(description)
        if priority is not None:
            fields.append("priority = ?")
            params.append(priority)
        if due_date is not None:
            fields.append("due_date = ?")
            params.append(due_date)
        if recurrence is not None:
            fields.append("recurrence = ?")
            params.append(recurrence)
        if status is not None:
            fields.append("status = ?")
            params.append(status.lower())
            if status.lower() == "completed":
                fields.append("completion_date = ?")
                params.append(now)
        if metadata is not None:
            fields.append("metadata_json = ?")
            params.append(json.dumps(metadata))

        params.append(task_id)
        query = f"UPDATE tasks SET {', '.join(fields)} WHERE id = ?;"

        with self.db_manager.transaction() as conn:
            cursor = conn.execute(query, tuple(params))
            return cursor.rowcount > 0

    def delete_task(self, task_id: str) -> bool:
        with self.db_manager.transaction() as conn:
            cursor = conn.execute("DELETE FROM tasks WHERE id = ?;", (task_id,))
            return cursor.rowcount > 0

    def list_tasks(
        self,
        status: Optional[str] = None,
        priority: Optional[int] = None,
        query: Optional[str] = None,
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        conn = self.connection
        cursor = conn.cursor()

        sql = "SELECT * FROM tasks WHERE 1=1"
        params: list[Any] = []

        if status:
            sql += " AND status = ?"
            params.append(status.lower())
        if priority is not None:
            sql += " AND priority = ?"
            params.append(priority)
        if query:
            sql += " AND (title LIKE ? OR description LIKE ?)"
            params.extend([f"%{query}%", f"%{query}%"])

        sql += " ORDER BY priority DESC, created_at ASC LIMIT ?;"
        params.append(limit)

        cursor.execute(sql, tuple(params))
        return [self._row_to_dict(row) for row in cursor.fetchall()]

    def _row_to_dict(self, row: Any) -> dict[str, Any]:
        meta = {}
        try:
            if "metadata_json" in row.keys() and row["metadata_json"]:
                meta = json.loads(row["metadata_json"])
        except Exception:
            pass

        return {
            "id": row["id"],
            "title": row["title"],
            "status": row["status"],
            "priority": row["priority"],
            "due_date": row["due_date"] if "due_date" in row.keys() else None,
            "description": row["description"] if "description" in row.keys() else "",
            "completion_date": row["completion_date"] if "completion_date" in row.keys() else None,
            "recurrence": row["recurrence"] if "recurrence" in row.keys() else None,
            "source": row["source"] if "source" in row.keys() else "user",
            "metadata": meta,
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
        }

