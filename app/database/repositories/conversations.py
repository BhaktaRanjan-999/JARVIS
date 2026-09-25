"""Repository for conversation threads and associated messages."""

from datetime import datetime, timezone
import json
from typing import Any, Optional
import uuid

from app.database.repositories.base import BaseRepository


class ConversationRepository(BaseRepository):
    """Manages CRUD persistence for conversations and message exchanges."""

    def create_conversation(self, title: str, metadata: Optional[dict[str, Any]] = None) -> str:
        conv_id = str(uuid.uuid4())
        now = datetime.now(timezone.utc).isoformat()
        metadata_json = json.dumps(metadata or {})

        with self.db_manager.transaction() as conn:
            conn.execute(
                "INSERT INTO conversations (id, title, created_at, updated_at, metadata_json) VALUES (?, ?, ?, ?, ?);",
                (conv_id, title, now, now, metadata_json),
            )
        return conv_id

    def get_conversation(self, conv_id: str) -> Optional[dict[str, Any]]:
        conn = self.connection
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM conversations WHERE id = ?;", (conv_id,))
        row = cursor.fetchone()
        if not row:
            return None
        return {
            "id": row["id"],
            "title": row["title"],
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
            "metadata": json.loads(row["metadata_json"] or "{}"),
        }

    def list_conversations(self, limit: int = 50) -> list[dict[str, Any]]:
        conn = self.connection
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM conversations ORDER BY updated_at DESC LIMIT ?;", (limit,))
        results = []
        for row in cursor.fetchall():
            results.append({
                "id": row["id"],
                "title": row["title"],
                "created_at": row["created_at"],
                "updated_at": row["updated_at"],
                "metadata": json.loads(row["metadata_json"] or "{}"),
            })
        return results

    def add_message(
        self,
        conversation_id: str,
        role: str,
        content: str,
        tool_calls: Optional[list[dict[str, Any]]] = None,
    ) -> str:
        msg_id = str(uuid.uuid4())
        now = datetime.now(timezone.utc).isoformat()
        tool_calls_json = json.dumps(tool_calls or [])

        with self.db_manager.transaction() as conn:
            conn.execute(
                """
                INSERT INTO messages (id, conversation_id, role, content, tool_calls_json, created_at)
                VALUES (?, ?, ?, ?, ?, ?);
                """,
                (msg_id, conversation_id, role, content, tool_calls_json, now),
            )
            # Update conversation updated_at
            conn.execute(
                "UPDATE conversations SET updated_at = ? WHERE id = ?;",
                (now, conversation_id),
            )
        return msg_id

    def get_messages(self, conversation_id: str) -> list[dict[str, Any]]:
        conn = self.connection
        cursor = conn.cursor()
        cursor.execute(
            "SELECT * FROM messages WHERE conversation_id = ? ORDER BY created_at ASC;",
            (conversation_id,),
        )
        messages = []
        for row in cursor.fetchall():
            messages.append({
                "id": row["id"],
                "conversation_id": row["conversation_id"],
                "role": row["role"],
                "content": row["content"],
                "tool_calls": json.loads(row["tool_calls_json"] or "[]"),
                "created_at": row["created_at"],
            })
        return messages

    def delete_conversation(self, conversation_id: str) -> bool:
        with self.db_manager.transaction() as conn:
            cursor = conn.execute("DELETE FROM conversations WHERE id = ?;", (conversation_id,))
            return cursor.rowcount > 0
