"""Repository for persisted user dynamic settings."""

from datetime import datetime, timezone
import json
from typing import Any, Optional

from app.database.repositories.base import BaseRepository


class SettingsRepository(BaseRepository):
    """Manages persistent dynamic settings stored in database."""

    def get_setting(self, key: str, default: Any = None) -> Any:
        conn = self.connection
        cursor = conn.cursor()
        cursor.execute("SELECT value_json FROM settings WHERE key = ?;", (key,))
        row = cursor.fetchone()
        if not row:
            return default
        try:
            return json.loads(row["value_json"])
        except Exception:
            return default

    def set_setting(self, key: str, value: Any) -> None:
        now = datetime.now(timezone.utc).isoformat()
        value_json = json.dumps(value)

        with self.db_manager.transaction() as conn:
            conn.execute(
                """
                INSERT INTO settings (key, value_json, updated_at)
                VALUES (?, ?, ?)
                ON CONFLICT(key) DO UPDATE SET
                    value_json = excluded.value_json,
                    updated_at = excluded.updated_at;
                """,
                (key, value_json, now),
            )

    def delete_setting(self, key: str) -> bool:
        with self.db_manager.transaction() as conn:
            cursor = conn.execute("DELETE FROM settings WHERE key = ?;", (key,))
            return cursor.rowcount > 0
