"""Repository for persistent notifications and notification history."""

import json
from datetime import datetime, timezone
from typing import Any, Optional
import uuid

from app.database.repositories.base import BaseRepository


class NotificationRepository(BaseRepository):
    """Manages notifications, delivery statuses, read states, and history."""

    def create_notification(
        self,
        title: str,
        message: str,
        level: str = "info",
        channel: str = "desktop",
        status: str = "pending",
        metadata: Optional[dict[str, Any]] = None,
    ) -> str:
        notif_id = str(uuid.uuid4())
        now = datetime.now(timezone.utc).isoformat()
        meta_json = json.dumps(metadata or {})

        with self.db_manager.transaction() as conn:
            conn.execute(
                """
                INSERT INTO notifications (
                    id, title, message, level, channel, status,
                    is_read, created_at, metadata_json
                )
                VALUES (?, ?, ?, ?, ?, ?, 0, ?, ?);
                """,
                (notif_id, title, message, level.lower(), channel.lower(), status.lower(), now, meta_json),
            )
        return notif_id

    def get_notification(self, notif_id: str) -> Optional[dict[str, Any]]:
        conn = self.connection
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM notifications WHERE id = ?;", (notif_id,))
        row = cursor.fetchone()
        if not row:
            return None
        return self._row_to_dict(row)

    def mark_delivered(self, notif_id: str) -> bool:
        now = datetime.now(timezone.utc).isoformat()
        with self.db_manager.transaction() as conn:
            cursor = conn.execute(
                "UPDATE notifications SET status = 'delivered', delivered_at = ? WHERE id = ?;",
                (now, notif_id),
            )
            return cursor.rowcount > 0

    def mark_as_read(self, notif_id: str, is_read: bool = True) -> bool:
        with self.db_manager.transaction() as conn:
            cursor = conn.execute(
                "UPDATE notifications SET is_read = ? WHERE id = ?;",
                (1 if is_read else 0, notif_id),
            )
            return cursor.rowcount > 0

    def mark_all_as_read(self) -> int:
        with self.db_manager.transaction() as conn:
            cursor = conn.execute("UPDATE notifications SET is_read = 1 WHERE is_read = 0;")
            return cursor.rowcount

    def update_status(self, notif_id: str, status: str) -> bool:
        with self.db_manager.transaction() as conn:
            cursor = conn.execute(
                "UPDATE notifications SET status = ? WHERE id = ?;",
                (status.lower(), notif_id),
            )
            return cursor.rowcount > 0

    def list_notifications(
        self,
        status: Optional[str] = None,
        unread_only: bool = False,
        limit: int = 50,
    ) -> list[dict[str, Any]]:
        conn = self.connection
        cursor = conn.cursor()

        sql = "SELECT * FROM notifications WHERE 1=1"
        params: list[Any] = []

        if status:
            sql += " AND status = ?"
            params.append(status.lower())
        if unread_only:
            sql += " AND is_read = 0"

        sql += " ORDER BY created_at DESC LIMIT ?;"
        params.append(limit)

        cursor.execute(sql, tuple(params))
        return [self._row_to_dict(row) for row in cursor.fetchall()]

    def delete_notification(self, notif_id: str) -> bool:
        with self.db_manager.transaction() as conn:
            cursor = conn.execute("DELETE FROM notifications WHERE id = ?;", (notif_id,))
            return cursor.rowcount > 0

    def clear_all(self) -> int:
        with self.db_manager.transaction() as conn:
            cursor = conn.execute("DELETE FROM notifications;")
            return cursor.rowcount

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
            "message": row["message"],
            "level": row["level"],
            "channel": row["channel"],
            "status": row["status"],
            "is_read": bool(row["is_read"]),
            "created_at": row["created_at"],
            "delivered_at": row["delivered_at"] if "delivered_at" in row.keys() else None,
            "metadata": meta,
        }
