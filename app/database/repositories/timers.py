"""Repository for persistent timers."""

import json
from datetime import datetime, timezone
from typing import Any, Optional
import uuid

from app.database.repositories.base import BaseRepository


class TimerRepository(BaseRepository):
    """Manages timers, active countdowns, remaining durations, and states."""

    def create_timer(
        self,
        label: str,
        duration_seconds: float,
        started_at: str,
        expires_at: str,
        status: str = "running",
        metadata: Optional[dict[str, Any]] = None,
    ) -> str:
        timer_id = str(uuid.uuid4())
        now = datetime.now(timezone.utc).isoformat()
        meta_json = json.dumps(metadata or {})

        with self.db_manager.transaction() as conn:
            conn.execute(
                """
                INSERT INTO timers (
                    id, label, duration_seconds, started_at, expires_at,
                    status, remaining_seconds, created_at, metadata_json
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?);
                """,
                (timer_id, label, duration_seconds, started_at, expires_at, status.lower(), duration_seconds, now, meta_json),
            )
        return timer_id

    def get_timer(self, timer_id: str) -> Optional[dict[str, Any]]:
        conn = self.connection
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM timers WHERE id = ?;", (timer_id,))
        row = cursor.fetchone()
        if not row:
            return None
        return self._row_to_dict(row)

    def update_status(
        self,
        timer_id: str,
        status: str,
        remaining_seconds: Optional[float] = None,
    ) -> bool:
        fields = ["status = ?"]
        params: list[Any] = [status.lower()]
        if remaining_seconds is not None:
            fields.append("remaining_seconds = ?")
            params.append(remaining_seconds)
        params.append(timer_id)

        with self.db_manager.transaction() as conn:
            cursor = conn.execute(
                f"UPDATE timers SET {', '.join(fields)} WHERE id = ?;",
                tuple(params),
            )
            return cursor.rowcount > 0

    def delete_timer(self, timer_id: str) -> bool:
        with self.db_manager.transaction() as conn:
            cursor = conn.execute("DELETE FROM timers WHERE id = ?;", (timer_id,))
            return cursor.rowcount > 0

    def list_timers(self, status: Optional[str] = None, limit: int = 50) -> list[dict[str, Any]]:
        conn = self.connection
        cursor = conn.cursor()

        if status:
            cursor.execute(
                "SELECT * FROM timers WHERE status = ? ORDER BY expires_at ASC LIMIT ?;",
                (status.lower(), limit),
            )
        else:
            cursor.execute(
                "SELECT * FROM timers ORDER BY expires_at ASC LIMIT ?;",
                (limit,),
            )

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
            "label": row["label"],
            "duration_seconds": row["duration_seconds"],
            "started_at": row["started_at"],
            "expires_at": row["expires_at"],
            "status": row["status"],
            "remaining_seconds": row["remaining_seconds"] if "remaining_seconds" in row.keys() else None,
            "created_at": row["created_at"],
            "metadata": meta,
        }
