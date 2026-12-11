"""Repository for persistent reminders."""

import json
from datetime import datetime, timezone
from typing import Any, Optional
import uuid

from app.database.repositories.base import BaseRepository


class ReminderRepository(BaseRepository):
    """Manages scheduled reminders, snooze cycles, and recurrence."""

    def create_reminder(
        self,
        title: str,
        due_at: str,
        due_at_local: str,
        recurrence: Optional[str] = None,
        notification_type: str = "both",
        metadata: Optional[dict[str, Any]] = None,
    ) -> str:
        reminder_id = str(uuid.uuid4())
        now = datetime.now(timezone.utc).isoformat()
        meta_json = json.dumps(metadata or {})

        with self.db_manager.transaction() as conn:
            conn.execute(
                """
                INSERT INTO reminders (
                    id, title, due_at, due_at_local, recurrence, status,
                    notification_type, snooze_count, created_at, updated_at, metadata_json
                )
                VALUES (?, ?, ?, ?, ?, 'scheduled', ?, 0, ?, ?, ?);
                """,
                (reminder_id, title, due_at, due_at_local, recurrence, notification_type, now, now, meta_json),
            )
        return reminder_id

    def get_reminder(self, reminder_id: str) -> Optional[dict[str, Any]]:
        conn = self.connection
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM reminders WHERE id = ?;", (reminder_id,))
        row = cursor.fetchone()
        if not row:
            return None
        return self._row_to_dict(row)

    def update_status(self, reminder_id: str, status: str) -> bool:
        now = datetime.now(timezone.utc).isoformat()
        with self.db_manager.transaction() as conn:
            cursor = conn.execute(
                "UPDATE reminders SET status = ?, updated_at = ? WHERE id = ?;",
                (status.lower(), now, reminder_id),
            )
            return cursor.rowcount > 0

    def snooze_reminder(self, reminder_id: str, new_due_at: str, new_due_at_local: str) -> bool:
        now = datetime.now(timezone.utc).isoformat()
        with self.db_manager.transaction() as conn:
            cursor = conn.execute(
                """
                UPDATE reminders
                SET due_at = ?, due_at_local = ?, status = 'scheduled',
                    snooze_count = snooze_count + 1, updated_at = ?
                WHERE id = ?;
                """,
                (new_due_at, new_due_at_local, now, reminder_id),
            )
            return cursor.rowcount > 0

    def update_reminder(
        self,
        reminder_id: str,
        title: Optional[str] = None,
        due_at: Optional[str] = None,
        due_at_local: Optional[str] = None,
        recurrence: Optional[str] = None,
        status: Optional[str] = None,
        notification_type: Optional[str] = None,
        metadata: Optional[dict[str, Any]] = None,
    ) -> bool:
        now = datetime.now(timezone.utc).isoformat()
        fields: list[str] = ["updated_at = ?"]
        params: list[Any] = [now]

        if title is not None:
            fields.append("title = ?")
            params.append(title)
        if due_at is not None:
            fields.append("due_at = ?")
            params.append(due_at)
        if due_at_local is not None:
            fields.append("due_at_local = ?")
            params.append(due_at_local)
        if recurrence is not None:
            fields.append("recurrence = ?")
            params.append(recurrence)
        if status is not None:
            fields.append("status = ?")
            params.append(status.lower())
        if notification_type is not None:
            fields.append("notification_type = ?")
            params.append(notification_type.lower())
        if metadata is not None:
            fields.append("metadata_json = ?")
            params.append(json.dumps(metadata))

        params.append(reminder_id)
        query = f"UPDATE reminders SET {', '.join(fields)} WHERE id = ?;"

        with self.db_manager.transaction() as conn:
            cursor = conn.execute(query, tuple(params))
            return cursor.rowcount > 0

    def delete_reminder(self, reminder_id: str) -> bool:
        with self.db_manager.transaction() as conn:
            cursor = conn.execute("DELETE FROM reminders WHERE id = ?;", (reminder_id,))
            return cursor.rowcount > 0

    def list_reminders(
        self,
        status: Optional[str] = None,
        due_before: Optional[str] = None,
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        conn = self.connection
        cursor = conn.cursor()

        sql = "SELECT * FROM reminders WHERE 1=1"
        params: list[Any] = []

        if status:
            sql += " AND status = ?"
            params.append(status.lower())
        if due_before:
            sql += " AND due_at <= ?"
            params.append(due_before)

        sql += " ORDER BY due_at ASC LIMIT ?;"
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
            "due_at": row["due_at"],
            "due_at_local": row["due_at_local"],
            "recurrence": row["recurrence"],
            "status": row["status"],
            "notification_type": row["notification_type"],
            "snooze_count": row["snooze_count"],
            "metadata": meta,
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
        }
