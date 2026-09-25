"""Unit tests for the security and permission framework."""

import pytest
from app.config.settings import SecuritySettings
from app.security.permissions import PermissionLevel
from app.security.policy import (
    ConfirmationDeniedError,
    PermissionDeniedError,
    SecurityManager,
)


def test_permission_level_hierarchy():
    """Verify ordering and confirmation rules for permission levels."""
    assert PermissionLevel.READ < PermissionLevel.SAFE_EXECUTE
    assert PermissionLevel.SAFE_EXECUTE < PermissionLevel.CONFIRM_REQUIRED
    assert PermissionLevel.CONFIRM_REQUIRED < PermissionLevel.SENSITIVE
    assert PermissionLevel.SENSITIVE < PermissionLevel.ADMIN

    assert not PermissionLevel.READ.requires_confirmation()
    assert not PermissionLevel.SAFE_EXECUTE.requires_confirmation()
    assert PermissionLevel.CONFIRM_REQUIRED.requires_confirmation()
    assert PermissionLevel.SENSITIVE.requires_confirmation()
    assert PermissionLevel.ADMIN.requires_confirmation()

    assert PermissionLevel.from_string("read") == PermissionLevel.READ
    assert PermissionLevel.from_string("admin") == PermissionLevel.ADMIN
    with pytest.raises(ValueError):
        PermissionLevel.from_string("INVALID_LEVEL")


def test_security_manager_auto_approval(repos):
    """Verify actions at or below default threshold are auto-approved."""
    settings = SecuritySettings(default_permission="SAFE_EXECUTE", require_confirmation=True)
    manager = SecurityManager(settings, audit_repo=repos["audit"])

    # READ is <= SAFE_EXECUTE -> Auto approved
    assert manager.authorize("test_read", PermissionLevel.READ) is True
    # SAFE_EXECUTE is <= SAFE_EXECUTE -> Auto approved
    assert manager.authorize("test_safe", PermissionLevel.SAFE_EXECUTE) is True

    # Audit log check
    logs = repos["audit"].list_audit_logs()
    assert any(l["status"] == "APPROVED_AUTO" for l in logs)


def test_security_manager_admin_blocked_by_default(repos):
    """Verify ADMIN privileges are strictly blocked by default."""
    settings = SecuritySettings(restricted_execution=True)
    manager = SecurityManager(settings, audit_repo=repos["audit"])

    with pytest.raises(PermissionDeniedError) as exc_info:
        manager.authorize("system_registry_write", PermissionLevel.ADMIN)

    assert "ADMIN privilege which is blocked" in str(exc_info.value)
    logs = repos["audit"].list_audit_logs(status="DENIED_ADMIN_BLOCKED")
    assert len(logs) == 1


def test_security_manager_confirmation_flow(repos):
    """Verify interactive user confirmation handling."""
    settings = SecuritySettings(default_permission="SAFE_EXECUTE", require_confirmation=True)
    manager = SecurityManager(settings, audit_repo=repos["audit"])

    # Without confirmation handler registered -> should fail
    with pytest.raises(PermissionDeniedError) as exc_info:
        manager.authorize("write_file", PermissionLevel.CONFIRM_REQUIRED)
    assert "no confirmation handler is available" in str(exc_info.value)

    # Register handler that approves
    manager.set_confirmation_handler(lambda action, level, ctx: True)
    assert manager.authorize("write_file", PermissionLevel.CONFIRM_REQUIRED) is True

    # Register handler that rejects
    manager.set_confirmation_handler(lambda action, level, ctx: False)
    with pytest.raises(ConfirmationDeniedError):
        manager.authorize("format_drive", PermissionLevel.CONFIRM_REQUIRED)
