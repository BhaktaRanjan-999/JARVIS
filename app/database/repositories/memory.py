"""Repository for long-term agent memory storage with SQLite persistence."""

from datetime import datetime, timezone
import json
from typing import Any, Optional
import uuid

from app.database.repositories.base import BaseRepository


class MemoryRepository(BaseRepository):
    """Manages associative and structured long-term memory records."""

    def set_memory(
        self,
        key: str,
        value: str,
        category: str = "general",
        confidence: float = 1.0,
        importance: float = 0.5,
        source: str = "explicit",
        metadata_json: str = "{}",
        is_active: int = 1,
        mem_id: Optional[str] = None,
    ) -> str:
        """Upsert a memory record by unique key."""
        now = datetime.now(timezone.utc).isoformat()
        target_id = mem_id or str(uuid.uuid4())

        with self.db_manager.transaction() as conn:
            conn.execute(
                """
                INSERT INTO memory (
                    id, key, value, category, confidence, importance, source,
                    last_accessed_at, is_active, metadata_json, created_at, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(key) DO UPDATE SET
                    value = excluded.value,
                    category = excluded.category,
                    confidence = excluded.confidence,
                    importance = excluded.importance,
                    source = excluded.source,
                    is_active = excluded.is_active,
                    metadata_json = excluded.metadata_json,
                    updated_at = excluded.updated_at;
                """,
                (
                    target_id,
                    key,
                    value,
                    category,
                    confidence,
                    importance,
                    source,
                    now,
                    is_active,
                    metadata_json,
                    now,
                    now,
                ),
            )
        return target_id

    def get_memory(self, key: str, active_only: bool = True) -> Optional[dict[str, Any]]:
        """Retrieve memory by key."""
        conn = self.connection
        cursor = conn.cursor()
        query = "SELECT * FROM memory WHERE key = ?"
        params: list[Any] = [key]
        if active_only:
            query += " AND is_active = 1"
        cursor.execute(query + ";", params)
        row = cursor.fetchone()
        if not row:
            return None
        return self._row_to_dict(row)

    def get_by_id(self, mem_id: str) -> Optional[dict[str, Any]]:
        """Retrieve memory by unique ID."""
        conn = self.connection
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM memory WHERE id = ?;", (mem_id,))
        row = cursor.fetchone()
        if not row:
            return None
        return self._row_to_dict(row)

    def list_memories(
        self,
        category: Optional[str] = None,
        active_only: bool = True,
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        """List stored memories with optional category filter and pagination."""
        conn = self.connection
        cursor = conn.cursor()
        conditions = []
        params: list[Any] = []

        if active_only:
            conditions.append("is_active = 1")
        if category:
            conditions.append("category = ?")
            params.append(category)

        where_clause = f"WHERE {' AND '.join(conditions)}" if conditions else ""
        query = f"SELECT * FROM memory {where_clause} ORDER BY importance DESC, updated_at DESC LIMIT ?;"
        params.append(limit)

        cursor.execute(query, params)
        return [self._row_to_dict(row) for row in cursor.fetchall()]

    def search_memories(
        self,
        query_text: str,
        category: Optional[str] = None,
        active_only: bool = True,
        limit: int = 20,
    ) -> list[dict[str, Any]]:
        """Search memories by content and key substring matching any term."""
        conn = self.connection
        cursor = conn.cursor()
        conditions = []
        params: list[Any] = []

        tokens = [t.strip() for t in query_text.split() if t.strip()]
        if tokens:
            token_clauses = []
            for t in tokens:
                p = f"%{t}%"
                token_clauses.append("(key LIKE ? OR value LIKE ? OR metadata_json LIKE ?)")
                params.extend([p, p, p])
            conditions.append(f"({' OR '.join(token_clauses)})")
        else:
            p = f"%{query_text}%"
            conditions.append("(key LIKE ? OR value LIKE ? OR metadata_json LIKE ?)")
            params.extend([p, p, p])

        if active_only:
            conditions.append("is_active = 1")
        if category:
            conditions.append("category = ?")
            params.append(category)

        where_clause = f"WHERE {' AND '.join(conditions)}"
        sql = f"SELECT * FROM memory {where_clause} ORDER BY importance DESC, updated_at DESC LIMIT ?;"
        params.append(limit)

        cursor.execute(sql, params)
        return [self._row_to_dict(row) for row in cursor.fetchall()]

    def touch_memory(self, key_or_id: str) -> None:
        """Update last_accessed_at timestamp."""
        now = datetime.now(timezone.utc).isoformat()
        with self.db_manager.transaction() as conn:
            conn.execute(
                "UPDATE memory SET last_accessed_at = ? WHERE key = ? OR id = ?;",
                (now, key_or_id, key_or_id),
            )

    def deactivate_memory(self, key_or_id: str) -> bool:
        """Soft-delete a memory record."""
        now = datetime.now(timezone.utc).isoformat()
        with self.db_manager.transaction() as conn:
            cursor = conn.execute(
                "UPDATE memory SET is_active = 0, updated_at = ? WHERE key = ? OR id = ?;",
                (now, key_or_id, key_or_id),
            )
            return cursor.rowcount > 0

    def delete_memory(self, key: str, hard: bool = False) -> bool:
        """Delete or deactivate a memory by key."""
        if not hard:
            return self.deactivate_memory(key)
        with self.db_manager.transaction() as conn:
            cursor = conn.execute("DELETE FROM memory WHERE key = ?;", (key,))
            return cursor.rowcount > 0

    def count_memories(self, active_only: bool = True) -> int:
        """Return total count of memory records."""
        conn = self.connection
        cursor = conn.cursor()
        query = "SELECT COUNT(*) FROM memory" + (" WHERE is_active = 1;" if active_only else ";")
        cursor.execute(query)
        row = cursor.fetchone()
        return row[0] if row else 0

    def _row_to_dict(self, row: Any) -> dict[str, Any]:
        """Convert SQLite Row to structured dictionary with fallback defaults."""
        d = {
            "id": row["id"],
            "key": row["key"],
            "value": row["value"],
            "category": row["category"],
            "confidence": row["confidence"],
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
        }
        # Optional fields from migration 2
        for col in ["importance", "source", "last_accessed_at", "is_active", "metadata_json"]:
            if col in row.keys():
                d[col] = row[col]
            else:
                if col == "importance":
                    d[col] = 0.5
                elif col == "source":
                    d[col] = "explicit"
                elif col == "is_active":
                    d[col] = 1
                elif col == "metadata_json":
                    d[col] = "{}"
                else:
                    d[col] = None
        return d
