"""PySide6 application manager coordinating event loop, window shell, tray, and single-instance IPC."""

import sys
from typing import TYPE_CHECKING, Optional
from PySide6.QtCore import QObject
from PySide6.QtWidgets import QApplication, QMessageBox

from app.core.single_instance import SingleInstanceManager
from app.logging import get_logger
from app.ui.main_window.window import MainWindow
from app.ui.settings.dialog import SettingsDialog
from app.ui.tray.manager import SystemTrayManager

if TYPE_CHECKING:
    from app.core.lifecycle import ApplicationLifecycle, LifecycleState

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
        self.single_instance: Optional[SingleInstanceManager] = None

    def initialize(self, enable_single_instance: bool = True) -> bool:
        """Initialize the QApplication instance, tray, single-instance guard, and main window shell."""
        self.qt_app = QApplication.instance()
        if not self.qt_app:
            self.qt_app = QApplication(sys.argv)
            self.qt_app.setApplicationName(self.settings.app.name)
            self.qt_app.setOrganizationName("JARVIS")

        # Crucial for Windows background / system-tray apps:
        # Closing the last window does NOT quit the application!
        self.qt_app.setQuitOnLastWindowClosed(False)

        # Single-instance guard
        if enable_single_instance:
            self.single_instance = SingleInstanceManager(app_id="jarvis_desktop_app", parent=self)
            if not self.single_instance.try_acquire():
                logger.info(
                    "Existing JARVIS instance detected. Requested window foreground and exiting duplicate.",
                    event="single_instance_exit",
                )
                return False

        # Initialize window and tray
        self.main_window = MainWindow(self.lifecycle)
        self.tray_manager = SystemTrayManager(self.lifecycle)

        if self.single_instance:
            self.single_instance.show_window_requested.connect(self.main_window.show_and_activate)

        # Register lifecycle state listener to update tray icon
        self.lifecycle.register_state_listener(self._on_lifecycle_state_changed)

        # Connect Tray signals
        self.tray_manager.open_requested.connect(self.main_window.show_and_activate)
        self.tray_manager.settings_requested.connect(self._show_settings)
        self.tray_manager.diagnostics_requested.connect(self._show_diagnostics)
        self.tray_manager.exit_requested.connect(self.quit)

        # Display system tray icon
        self.tray_manager.show()

        # Update initial tray state to reflect lifecycle
        self._on_lifecycle_state_changed(self.lifecycle.state)

        # Decide whether to show window on startup
        if not self.settings.app.start_minimized:
            self.main_window.show_and_activate()
        else:
            logger.info("Application started minimized to system tray.", event="tray_minimized_start")

        return True

    def _on_lifecycle_state_changed(self, state: "LifecycleState") -> None:
        """Reflect lifecycle state transitions dynamically on tray icon and tooltip."""
        if not self.tray_manager:
            return
        state_name = getattr(state, "name", str(state))
        if state_name in ("READY", "WAKEWORD_INITIALIZED"):
            self.tray_manager.set_state("READY")
        elif state_name == "PAUSED":
            self.tray_manager.set_state("PAUSED")
        elif state_name in ("ERROR", "STOPPED"):
            self.tray_manager.set_state("ERROR")
        else:
            self.tray_manager.set_state("STARTING")

    def _show_settings(self) -> None:
        dlg = SettingsDialog(self.lifecycle, self.main_window)
        dlg.exec()

    def _show_diagnostics(self) -> None:
        lines = [f"• {k.upper()}: {v}" for k, v in self.lifecycle.service_statuses.items()]
        msg = f"JARVIS State: {self.lifecycle.state.name}\n\n" + "\n".join(lines)
        QMessageBox.information(self.main_window, "JARVIS Diagnostics", msg)

    def notify_startup_error(self, service: str, error_msg: str) -> None:
        """Display non-fatal startup error in system tray balloon."""
        if self.tray_manager:
            self.tray_manager.set_state("ERROR")
            self.tray_manager.show_message(
                f"JARVIS: {service} Warning",
                f"Startup warning encountered: {error_msg}\nJARVIS continues running in background.",
                is_error=True,
            )

    def exec(self) -> int:
        """Run Qt event loop."""
        if self.qt_app:
            return self.qt_app.exec()
        return 0

    def quit(self) -> None:
        """Exit the Qt event loop and clean up single-instance IPC."""
        logger.info("Terminating PySide6 application loop", event="ui_quit")
        if self.single_instance:
            self.single_instance.cleanup()
        if self.main_window:
            self.main_window.hide()
        if self.tray_manager:
            self.tray_manager.hide()
        if self.qt_app:
            self.qt_app.quit()
