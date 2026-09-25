"""Security audit logging helpers."""

from typing import Any, Optional
from app.database.repositories.audit import AuditRepository
from app.logging import get_logger

logger = get_logger("security.audit")


class SecurityAuditor:
    """Convenience helper to record security actions and anomalies."""

    def __init__(self, audit_repo: AuditRepository):
        self.audit_repo = audit_repo

    def record_event(
        self,
        action: str,
        permission_level: str,
        status: str,
        details: Optional[dict[str, Any]] = None,
    ) -> None:
        try:
            self.audit_repo.log_audit(
                component="security",
                action=action,
                permission_level=permission_level,
                status=status,
                details=details,
            )
        except Exception as e:
            logger.error("Failed to write audit event", event="record_failed", error=str(e))
