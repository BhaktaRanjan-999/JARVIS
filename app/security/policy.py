"""Security policy engine and authorization manager."""

from typing import Any, Callable, Optional
from app.config.settings import SecuritySettings
from app.database.repositories.audit import AuditRepository
from app.logging import get_logger
from app.security.permissions import PermissionLevel

logger = get_logger("security")


class SecurityError(Exception):
    """Base exception for security and permission violations."""
    pass


class PermissionDeniedError(SecurityError):
    """Raised when an operation is denied due to insufficient permissions."""
    pass


class ConfirmationDeniedError(SecurityError):
    """Raised when an interactive user confirmation is rejected."""
    pass


class SecurityManager:
    """Evaluates execution policies, manages user confirmations, and logs audit events."""

    def __init__(
        self,
        settings: SecuritySettings,
        audit_repo: Optional[AuditRepository] = None,
        confirmation_handler: Optional[Callable[[str, PermissionLevel, dict[str, Any]], bool]] = None,
    ):
        self.settings = settings
        self.audit_repo = audit_repo
        self.confirmation_handler = confirmation_handler
        self.default_permission = PermissionLevel.from_string(settings.default_permission)

    def set_confirmation_handler(
        self, handler: Callable[[str, PermissionLevel, dict[str, Any]], bool]
    ) -> None:
        """Register a callback (e.g., PySide6 dialog or CLI prompt) for user confirmations."""
        self.confirmation_handler = handler

    def authorize(
        self,
        action_name: str,
        required_level: PermissionLevel,
        context: Optional[dict[str, Any]] = None,
    ) -> bool:
        """Evaluate if an action is authorized according to active security policy.

        Returns True if authorized, or raises PermissionDeniedError/ConfirmationDeniedError.
        """
        ctx = context or {}

        # 1. Strictly block ADMIN permissions by default
        if required_level >= PermissionLevel.ADMIN and self.settings.restricted_execution:
            msg = f"Action '{action_name}' requires ADMIN privilege which is blocked by security policy."
            self._log_audit(action_name, required_level, "DENIED_ADMIN_BLOCKED", ctx)
            logger.warning(msg, event="permission_denied_admin")
            raise PermissionDeniedError(msg)

        # 2. Check if auto-approved by default threshold
        if required_level <= self.default_permission:
            self._log_audit(action_name, required_level, "APPROVED_AUTO", ctx)
            logger.debug(
                f"Action '{action_name}' auto-approved at {required_level.name}",
                event="permission_approved_auto",
            )
            return True

        # 3. Action exceeds auto-approved tier: check confirmation requirement
        if self.settings.require_confirmation or required_level.requires_confirmation():
            if not self.confirmation_handler:
                msg = (
                    f"Action '{action_name}' requires confirmation ({required_level.name}), "
                    f"but no confirmation handler is available."
                )
                self._log_audit(action_name, required_level, "DENIED_NO_HANDLER", ctx)
                logger.error(msg, event="confirmation_no_handler")
                raise PermissionDeniedError(msg)

            # Prompt user for confirmation
            approved = self.confirmation_handler(action_name, required_level, ctx)
            if not approved:
                msg = f"User explicitly denied confirmation for action '{action_name}'."
                self._log_audit(action_name, required_level, "DENIED_USER_REJECTED", ctx)
                logger.warning(msg, event="confirmation_rejected")
                raise ConfirmationDeniedError(msg)

            self._log_audit(action_name, required_level, "APPROVED_USER_CONFIRMED", ctx)
            logger.info(
                f"Action '{action_name}' confirmed by user ({required_level.name})",
                event="confirmation_approved",
            )
            return True

        # Deny by default if no rule explicitly approved
        self._log_audit(action_name, required_level, "DENIED_DEFAULT", ctx)
        raise PermissionDeniedError(f"Action '{action_name}' is not permitted under current policy.")

    def _log_audit(
        self,
        action: str,
        level: PermissionLevel,
        status: str,
        details: dict[str, Any],
    ) -> None:
        if not self.settings.audit_enabled or not self.audit_repo:
            return
        try:
            self.audit_repo.log_audit(
                component="security",
                action=action,
                permission_level=level.name,
                status=status,
                details=details,
            )
        except Exception as e:
            logger.error("Failed to write security audit log", event="audit_write_failed", error=str(e))
