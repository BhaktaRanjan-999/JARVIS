"""Repository for persistent security and execution audit logging."""

from datetime import datetime, timezone
import json
from typing import Any, Optional

from app.database.repositories.base import BaseRepository
from app.logging.redaction import redact_sensitive_data


class AuditRepository(BaseRepository):
    """Manages recording and querying security audit events."""

    def log_audit(
        self,
        component: str,
        action: str,
        permission_level: str,
        status: str,
        details: Optional[dict[str, Any]] = None,
    ) -> int:
        now = datetime.now(timezone.utc).isoformat()
        clean_details = redact_sensitive_data(details or {})
        details_json = json.dumps(clean_details)

        with self.db_manager.transaction() as conn:
            cursor = conn.execute(
                """
                INSERT INTO audit_logs (timestamp, component, action, permission_level, status, details_json)
                VALUES (?, ?, ?, ?, ?, ?);
                """,
                (now, component, action, permission_level, status, details_json),
            )
            return cursor.lastrowid or 0

    def list_audit_logs(
        self,
        limit: int = 100,
        component: Optional[str] = None,
        status: Optional[str] = None,
    ) -> list[dict[str, Any]]:
        conn = self.connection
        cursor = conn.cursor()

        query = "SELECT * FROM audit_logs WHERE 1=1"
        params: list[Any] = []

        if component:
            query += " AND component = ?"
            params.append(component)
        if status:
            query += " AND status = ?"
            params.append(status)

        query += " ORDER BY id DESC LIMIT ?;"
        params.append(limit)

        cursor.execute(query, tuple(params))
        results = []
        for row in cursor.fetchall():
            results.append({
                "id": row["id"],
                "timestamp": row["timestamp"],
                "component": row["component"],
                "action": row["action"],
                "permission_level": row["permission_level"],
                "status": row["status"],
                "details": json.loads(row["details_json"] or "{}"),
            })
        return results

    # Backward-compatible convenience aliases
    log_event = log_audit
    get_logs = list_audit_logs
