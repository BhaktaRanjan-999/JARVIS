"""Repository for assistant tasks and reminders."""

from datetime import datetime, timezone
from typing import Any, Optional
import uuid

from app.database.repositories.base import BaseRepository


class TaskRepository(BaseRepository):
    """Manages tasks, statuses, priorities, and deadlines."""

    def create_task(self, title: str, priority: int = 1, due_date: Optional[str] = None) -> str:
        task_id = str(uuid.uuid4())
        now = datetime.now(timezone.utc).isoformat()

        with self.db_manager.transaction() as conn:
            conn.execute(
                """
                INSERT INTO tasks (id, title, status, priority, due_date, created_at, updated_at)
                VALUES (?, ?, 'pending', ?, ?, ?, ?);
                """,
                (task_id, title, priority, due_date, now, now),
            )
        return task_id

    def update_task_status(self, task_id: str, status: str) -> bool:
        now = datetime.now(timezone.utc).isoformat()
        with self.db_manager.transaction() as conn:
            cursor = conn.execute(
                "UPDATE tasks SET status = ?, updated_at = ? WHERE id = ?;",
                (status, now, task_id),
            )
            return cursor.rowcount > 0

    def list_tasks(self, status: Optional[str] = None) -> list[dict[str, Any]]:
        conn = self.connection
        cursor = conn.cursor()
        if status:
            cursor.execute("SELECT * FROM tasks WHERE status = ? ORDER BY priority DESC, created_at ASC;", (status,))
        else:
            cursor.execute("SELECT * FROM tasks ORDER BY priority DESC, created_at ASC;")

        return [
            {
                "id": row["id"],
                "title": row["title"],
                "status": row["status"],
                "priority": row["priority"],
                "due_date": row["due_date"],
                "created_at": row["created_at"],
                "updated_at": row["updated_at"],
            }
            for row in cursor.fetchall()
        ]
