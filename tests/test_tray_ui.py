"""Unit tests for PySide6 desktop window and Windows system tray foundation."""

import os
import pytest
from PySide6.QtGui import QCloseEvent
from PySide6.QtWidgets import QApplication

from app.core.lifecycle import ApplicationLifecycle
from app.ui.app import JarvisApp
from app.ui.main_window.window import MainWindow
from app.ui.tray.manager import SystemTrayManager, create_default_tray_icon


def test_create_default_tray_icon():
    """Verify procedural creation of system tray icon."""
    # Ensure QApplication exists for QPixmap
    app = QApplication.instance() or QApplication([])
    icon = create_default_tray_icon()
    assert not icon.isNull()


def test_ui_app_and_tray_initialization(test_settings):
    """Verify complete PySide6 app, window, and tray initialization."""
    lifecycle = ApplicationLifecycle(test_settings)
    lifecycle.initialize(headless=True)  # Init core services first

    ui_app = JarvisApp(lifecycle)
    ui_app.initialize(enable_single_instance=False)

    assert ui_app.qt_app is not None
    assert ui_app.main_window is not None
    assert ui_app.tray_manager is not None

    # Verify quit on last window closed is False (crucial for system tray)
    assert ui_app.qt_app.quitOnLastWindowClosed() is False

    # Check window title
    assert test_settings.app.name in ui_app.main_window.windowTitle()

    # Verify close event minimizes/hides window without terminating app
    close_event = QCloseEvent()
    ui_app.main_window.closeEvent(close_event)
    assert not close_event.isAccepted()  # Event was ignored
    assert not ui_app.main_window.isVisible()  # Window was hidden

    # Clean up
    ui_app.quit()
    lifecycle.shutdown()
