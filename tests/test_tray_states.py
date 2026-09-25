"""Unit tests for system tray visual state indicators and menu actions."""

import pytest
from PySide6.QtWidgets import QApplication

from app.core.lifecycle import ApplicationLifecycle
from app.ui.tray.manager import SystemTrayManager, create_state_tray_icon


def test_create_state_tray_icons():
    """Verify procedural generation of icons for all 4 states."""
    for state in ["STARTING", "READY", "PAUSED", "ERROR"]:
        icon = create_state_tray_icon(state)
        assert not icon.isNull(), f"Icon for state '{state}' should not be null"


def test_tray_menu_actions_and_state_toggling(test_settings):
    """Verify context menu actions and dynamic pause/resume toggling."""
    lifecycle = ApplicationLifecycle(test_settings)
    lifecycle.initialize(headless=True)

    tray = SystemTrayManager(lifecycle)

    # Initial state is STARTING
    assert "STARTING" in tray.action_status.text()
    assert tray.action_pause.isVisible() is True
    assert tray.action_resume.isVisible() is False

    # Transition to READY
    tray.set_state("READY")
    assert "READY" in tray.action_status.text()
    assert tray.action_pause.isVisible() is True
    assert tray.action_resume.isVisible() is False

    # Trigger pause
    tray._on_pause_clicked()
    assert "PAUSED" in tray.action_status.text()
    assert tray.action_pause.isVisible() is False
    assert tray.action_resume.isVisible() is True

    # Trigger resume
    tray._on_resume_clicked()
    assert "READY" in tray.action_status.text()
    assert tray.action_pause.isVisible() is True
    assert tray.action_resume.isVisible() is False

    # Transition to ERROR
    tray.set_state("ERROR")
    assert "ERROR" in tray.action_status.text()

    lifecycle.shutdown()
