"""Tests for Skill 1: Controlled Application Launcher."""

import os
from pathlib import Path
import pytest
from app.security.permissions import PermissionLevel
from app.tools.builtin.app_launcher import (
    ControlledAppRegistry,
    LaunchAppInput,
    LaunchAppTool,
)


def test_controlled_app_registry_known_applications():
    """Verify registry resolves pre-approved canonical applications."""
    for app in ["chrome", "calculator", "calc", "notepad", "discord", "cmd", "explorer"]:
        approved, target, reason = ControlledAppRegistry.resolve_app(app)
        assert approved is True, f"Expected {app} to be approved, got reason: {reason}"
        assert target != ""


def test_controlled_app_registry_disallows_dangerous_scripts(tmp_path):
    """Verify registry rejects shell scripts, batch files, and powershell scripts."""
    for ext in [".bat", ".cmd", ".vbs", ".ps1", ".scr"]:
        script_file = tmp_path / f"malicious{ext}"
        script_file.write_text("echo evil")
        approved, target, reason = ControlledAppRegistry.resolve_app(str(script_file))
        assert approved is False
        assert "blocked" in reason.lower() or "only executable" in reason.lower()


def test_controlled_app_registry_disallows_arbitrary_unapproved_directory(tmp_path):
    """Verify registry rejects an .exe from an arbitrary unapproved user directory."""
    random_exe = tmp_path / "custom_unapproved.exe"
    random_exe.write_bytes(b"MZ\x90\x00")
    approved, target, reason = ControlledAppRegistry.resolve_app(str(random_exe))
    assert approved is False
    assert "not located in an approved" in reason.lower()


def test_controlled_app_registry_unknown_name():
    """Verify registry rejects unknown arbitrary app names."""
    approved, target, reason = ControlledAppRegistry.resolve_app("some_completely_fake_application_12345")
    assert approved is False
    assert "not registered" in reason.lower()


def test_launch_app_tool_dry_run():
    """Verify LaunchAppTool executes in dry_run mode safely without spawning processes."""
    tool = LaunchAppTool()
    assert tool.name == "launch_app"
    assert tool.required_permission == PermissionLevel.SAFE_EXECUTE

    res = tool.execute(LaunchAppInput(app_name="notepad", dry_run=True))
    assert res.success is True
    assert res.data["status"] == "launched"
    assert res.data["dry_run"] is True
    assert "notepad.exe" in res.data["target"].lower()


def test_launch_app_tool_rejection():
    """Verify LaunchAppTool properly fails when an unapproved app is requested."""
    tool = LaunchAppTool()
    res = tool.execute(LaunchAppInput(app_name="malicious_virus.bat", dry_run=True))
    assert res.success is False
    assert "denied" in res.error.lower()


def test_launch_app_tool_input_validation():
    """Verify run() validates input parameters schema."""
    tool = LaunchAppTool()
    res = tool.run({"app_name": "calc", "dry_run": True})
    assert res.success is True
    assert res.data["target"] == "calc.exe"
