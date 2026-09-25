"""Repository for long-term agent memory storage."""

from datetime import datetime, timezone
from typing import Any, Optional
import uuid

from app.database.repositories.base import BaseRepository


class MemoryRepository(BaseRepository):
    """Manages associative long-term memory records."""

    def set_memory(
        self,
        key: str,
        value: str,
        category: str = "general",
        confidence: float = 1.0,
    ) -> str:
        now = datetime.now(timezone.utc).isoformat()
        mem_id = str(uuid.uuid4())

        with self.db_manager.transaction() as conn:
            conn.execute(
                """
                INSERT INTO memory (id, key, value, category, confidence, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(key) DO UPDATE SET
                    value = excluded.value,
                    category = excluded.category,
                    confidence = excluded.confidence,
                    updated_at = excluded.updated_at;
                """,
                (mem_id, key, value, category, confidence, now, now),
            )
        return mem_id

    def get_memory(self, key: str) -> Optional[dict[str, Any]]:
        conn = self.connection
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM memory WHERE key = ?;", (key,))
        row = cursor.fetchone()
        if not row:
            return None
        return {
            "id": row["id"],
            "key": row["key"],
            "value": row["value"],
            "category": row["category"],
            "confidence": row["confidence"],
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
        }

    def list_memories(self, category: Optional[str] = None, limit: int = 100) -> list[dict[str, Any]]:
        conn = self.connection
        cursor = conn.cursor()
        if category:
            cursor.execute("SELECT * FROM memory WHERE category = ? ORDER BY updated_at DESC LIMIT ?;", (category, limit))
        else:
            cursor.execute("SELECT * FROM memory ORDER BY updated_at DESC LIMIT ?;", (limit,))

        return [
            {
                "id": row["id"],
                "key": row["key"],
                "value": row["value"],
                "category": row["category"],
                "confidence": row["confidence"],
                "created_at": row["created_at"],
                "updated_at": row["updated_at"],
            }
            for row in cursor.fetchall()
        ]

    def delete_memory(self, key: str) -> bool:
        with self.db_manager.transaction() as conn:
            cursor = conn.execute("DELETE FROM memory WHERE key = ?;", (key,))
            return cursor.rowcount > 0
