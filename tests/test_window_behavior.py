"""Unit tests for window-to-tray minimization, restore, and exit behaviors."""

import pytest
from PySide6.QtGui import QCloseEvent
from PySide6.QtWidgets import QApplication

from app.core.lifecycle import ApplicationLifecycle, LifecycleState
from app.ui.main_window.window import MainWindow
from app.ui.settings.dialog import SettingsDialog


def test_window_minimize_and_restore(test_settings):
    """Verify explicit minimize and restore methods."""
    lifecycle = ApplicationLifecycle(test_settings)
    lifecycle.initialize(headless=True)

    win = MainWindow(lifecycle)
    win.show()
    assert win.isVisible() is True

    # Minimize to tray
    win.minimize_to_tray()
    assert win.isVisible() is False

    # Restore from tray
    win.restore_from_tray()
    assert win.isVisible() is True

    win.hide()
    lifecycle.shutdown()


def test_close_event_with_close_to_tray_enabled(test_settings):
    """Verify closeEvent ignores close and minimizes to tray when close_to_tray is True."""
    test_settings.ui.close_to_tray = True
    lifecycle = ApplicationLifecycle(test_settings)
    lifecycle.initialize(headless=True)

    win = MainWindow(lifecycle)
    win.show()

    event = QCloseEvent()
    win.closeEvent(event)

    # Event should be ignored, window hidden, but lifecycle still READY
    assert not event.isAccepted()
    assert win.isVisible() is False
    assert lifecycle.state == LifecycleState.READY

    lifecycle.shutdown()


def test_close_event_with_close_to_tray_disabled(test_settings):
    """Verify closeEvent accepts close and initiates shutdown when close_to_tray is False."""
    test_settings.ui.close_to_tray = False
    lifecycle = ApplicationLifecycle(test_settings)
    lifecycle.initialize(headless=True)

    win = MainWindow(lifecycle)
    win.show()

    event = QCloseEvent()
    win.closeEvent(event)

    # Event should be accepted and lifecycle should transition to STOPPED
    assert event.isAccepted()
    assert lifecycle.state == LifecycleState.STOPPED


def test_settings_dialog_toggles(test_settings):
    """Verify SettingsDialog toggling updates runtime settings."""
    lifecycle = ApplicationLifecycle(test_settings)
    lifecycle.initialize(headless=True)

    dlg = SettingsDialog(lifecycle)
    assert dlg.chk_close_tray.isChecked() is True

    # Uncheck close to tray
    dlg.chk_close_tray.setChecked(False)
    assert test_settings.ui.close_to_tray is False

    # Check close to tray
    dlg.chk_close_tray.setChecked(True)
    assert test_settings.ui.close_to_tray is True

    lifecycle.shutdown()
