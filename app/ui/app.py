"""PySide6 application manager coordinating event loop, window shell, and tray."""

import sys
from typing import TYPE_CHECKING, Optional
from PySide6.QtCore import QObject
from PySide6.QtWidgets import QApplication, QMessageBox

from app.logging import get_logger
from app.ui.main_window.window import MainWindow
from app.ui.settings.dialog import SettingsDialog
from app.ui.tray.manager import SystemTrayManager

if TYPE_CHECKING:
    from app.core.lifecycle import ApplicationLifecycle

logger = get_logger("ui.app")


class JarvisApp(QObject):
    """Encapsulates the PySide6 Qt application runtime and desktop interfaces."""

    def __init__(self, lifecycle: "ApplicationLifecycle"):
        super().__init__()
        self.lifecycle = lifecycle
        self.settings = lifecycle.settings
        self.qt_app: Optional[QApplication] = None
        self.main_window: Optional[MainWindow] = None
        self.tray_manager: Optional[SystemTrayManager] = None

    def initialize(self) -> None:
        """Initialize the QApplication instance, tray, and main window shell."""
        self.qt_app = QApplication.instance()
        if not self.qt_app:
            self.qt_app = QApplication(sys.argv)
            self.qt_app.setApplicationName(self.settings.app.name)
            self.qt_app.setOrganizationName("JARVIS")

        # Crucial for Windows background / system-tray apps:
        # Closing the last window does NOT quit the application!
        self.qt_app.setQuitOnLastWindowClosed(False)

        # Initialize window and tray
        self.main_window = MainWindow(self.lifecycle)
        self.tray_manager = SystemTrayManager(self.lifecycle)

        # Connect Tray signals
        self.tray_manager.open_requested.connect(self.main_window.show_and_activate)
        self.tray_manager.settings_requested.connect(self._show_settings)
        self.tray_manager.security_requested.connect(self._show_security)
        self.tray_manager.skills_requested.connect(self._show_skills)
        self.tray_manager.diagnostics_requested.connect(self._show_diagnostics)
        self.tray_manager.exit_requested.connect(self.quit)

        # Display system tray icon
        self.tray_manager.show()

        # Decide whether to show window on startup
        if not self.settings.app.start_minimized:
            self.main_window.show_and_activate()
        else:
            logger.info("Application started minimized to system tray.", event="tray_minimized_start")

    def _show_settings(self) -> None:
        dlg = SettingsDialog(self.main_window)
        dlg.exec()

    def _show_security(self) -> None:
        perm_info = (
            f"Active Policy Tier: {self.settings.security.default_permission}\n"
            f"Require Confirmation: {self.settings.security.require_confirmation}\n"
            f"Audit Logging: {self.settings.security.audit_enabled}\n"
            f"Restricted Execution: {self.settings.security.restricted_execution}\n\n"
            "All tools require explicit security permissions before invocation."
        )
        QMessageBox.information(self.main_window, "JARVIS Security & Permissions", perm_info)

    def _show_skills(self) -> None:
        tools = self.lifecycle.container.tool_registry.list_tools()
        lines = [f"• {t.name} [{t.required_permission.name}]: {t.description}" for t in tools]
        msg = "Registered Skills & Tools:\n\n" + "\n\n".join(lines)
        QMessageBox.information(self.main_window, "JARVIS Skills & Tools", msg)

    def _show_diagnostics(self) -> None:
        lines = [f"• {k.upper()}: {v}" for k, v in self.lifecycle.service_statuses.items()]
        msg = f"JARVIS State: {self.lifecycle.state.name}\n\n" + "\n".join(lines)
        QMessageBox.information(self.main_window, "JARVIS Diagnostics", msg)

    def exec(self) -> int:
        """Run Qt event loop."""
        if self.qt_app:
            return self.qt_app.exec()
        return 0

    def quit(self) -> None:
        """Exit the Qt event loop."""
        logger.info("Terminating PySide6 application loop", event="ui_quit")
        if self.main_window:
            self.main_window.hide()
        if self.tray_manager:
            self.tray_manager.hide()
        if self.qt_app:
            self.qt_app.quit()
