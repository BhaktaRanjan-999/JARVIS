"""Windows system tray manager with state indicators and desktop notifications."""

from typing import TYPE_CHECKING, Optional
from PySide6.QtCore import Qt, QObject, Signal
from PySide6.QtGui import QAction, QColor, QFont, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import QMenu, QSystemTrayIcon

from app.logging import get_logger

if TYPE_CHECKING:
    from app.core.lifecycle import ApplicationLifecycle

logger = get_logger("ui.tray")


def create_state_tray_icon(state: str = "READY") -> QIcon:
    """Procedurally create high-DPI state-colored system tray icons for Windows.

    Supported states:
    - STARTING: Amber / Gold glowing reactor
    - READY: Vibrant Cyan / Blue arc reactor
    - PAUSED: Dimmed Slate / Gray reactor with pause glyph
    - ERROR: Crimson / Red reactor with alert glyph
    """
    size = 64
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.GlobalColor.transparent)

    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)

    norm_state = state.upper()

    if norm_state in ("STARTING", "CONFIGURING", "INITIALIZING"):
        # Amber / Gold pulsing state
        painter.setBrush(QColor(35, 25, 10))
        painter.setPen(QColor(245, 158, 11))
        painter.drawEllipse(4, 4, size - 8, size - 8)

        painter.setBrush(QColor(251, 191, 36, 160))
        painter.setPen(QColor(252, 211, 77))
        painter.drawEllipse(16, 16, size - 32, size - 32)

        painter.setBrush(QColor(255, 255, 255))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawEllipse(24, 24, size - 48, size - 48)

    elif norm_state == "PAUSED":
        # Muted Slate with pause glyph
        painter.setBrush(QColor(20, 24, 33))
        painter.setPen(QColor(100, 116, 139))
        painter.drawEllipse(4, 4, size - 8, size - 8)

        painter.setBrush(QColor(148, 163, 184, 180))
        painter.setPen(Qt.PenStyle.NoPen)
        # Draw two pause bars
        painter.drawRoundedRect(22, 20, 6, 24, 2, 2)
        painter.drawRoundedRect(36, 20, 6, 24, 2, 2)

    elif norm_state in ("ERROR", "FAILED"):
        # Crimson / Red alert state
        painter.setBrush(QColor(45, 10, 10))
        painter.setPen(QColor(239, 68, 68))
        painter.drawEllipse(4, 4, size - 8, size - 8)

        painter.setBrush(QColor(248, 113, 113, 180))
        painter.setPen(QColor(254, 202, 202))
        painter.drawEllipse(16, 16, size - 32, size - 32)

        # Exclamation point in center
        painter.setBrush(QColor(255, 255, 255))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawRoundedRect(30, 20, 4, 14, 2, 2)
        painter.drawEllipse(30, 38, 4, 4)

    else:
        # READY (Default Cyan / Blue arc-reactor)
        painter.setBrush(QColor(10, 25, 45))
        painter.setPen(QColor(0, 210, 255))
        painter.drawEllipse(4, 4, size - 8, size - 8)

        painter.setBrush(QColor(0, 180, 255, 140))
        painter.setPen(QColor(0, 255, 230))
        painter.drawEllipse(16, 16, size - 32, size - 32)

        painter.setBrush(QColor(255, 255, 255))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawEllipse(24, 24, size - 48, size - 48)

    painter.end()
    return QIcon(pixmap)


def create_default_tray_icon() -> QIcon:
    """Convenience alias for default READY tray icon."""
    return create_state_tray_icon("READY")


class SystemTrayManager(QObject):
    """Manages the Windows system tray icon, context menu, and desktop notifications."""

    open_requested = Signal()
    settings_requested = Signal()
    diagnostics_requested = Signal()
    restart_requested = Signal()
    exit_requested = Signal()

    def __init__(self, lifecycle: "ApplicationLifecycle", parent: Optional[QObject] = None):
        super().__init__(parent)
        self.lifecycle = lifecycle
        self.tray_icon = QSystemTrayIcon(parent)
        self.current_state = "STARTING"
        self.tray_icon.setIcon(create_state_tray_icon(self.current_state))
        self.tray_icon.setToolTip("JARVIS Desktop Assistant (Starting...)")

        self._build_menu()
        self.tray_icon.activated.connect(self._on_tray_activated)

    def _build_menu(self) -> None:
        """Construct the Windows system tray context menu matching requested specifications."""
        menu = QMenu()
        menu.setStyleSheet("""
            QMenu {
                background-color: #121824;
                color: #E2E8F0;
                border: 1px solid #1E293B;
                padding: 4px;
                font-family: 'Segoe UI', sans-serif;
                font-size: 13px;
            }
            QMenu::item {
                padding: 6px 24px 6px 12px;
                border-radius: 4px;
            }
            QMenu::item:selected {
                background-color: #1E3A5F;
                color: #38BDF8;
            }
            QMenu::separator {
                height: 1px;
                background-color: #1E293B;
                margin: 4px 0px;
            }
        """)

        # 1. Open JARVIS
        action_open = QAction("Open JARVIS", menu)
        font_bold = QFont()
        font_bold.setBold(True)
        action_open.setFont(font_bold)
        action_open.triggered.connect(self._on_open_clicked)
        menu.addAction(action_open)

        # 2. Status
        self.action_status = QAction(f"Status: {self.current_state}", menu)
        self.action_status.setEnabled(False)
        menu.addAction(self.action_status)

        menu.addSeparator()

        # 3. Pause JARVIS / 4. Resume JARVIS
        self.action_pause = QAction("Pause JARVIS", menu)
        self.action_pause.triggered.connect(self._on_pause_clicked)
        menu.addAction(self.action_pause)

        self.action_resume = QAction("Resume JARVIS", menu)
        self.action_resume.triggered.connect(self._on_resume_clicked)
        self.action_resume.setVisible(False)
        menu.addAction(self.action_resume)

        menu.addSeparator()

        # 5. Settings
        action_settings = QAction("Settings", menu)
        action_settings.triggered.connect(lambda: self.settings_requested.emit())
        menu.addAction(action_settings)

        # 6. Diagnostics
        action_diag = QAction("Diagnostics", menu)
        action_diag.triggered.connect(lambda: self.diagnostics_requested.emit())
        menu.addAction(action_diag)

        menu.addSeparator()

        # 7. Restart
        action_restart = QAction("Restart", menu)
        action_restart.triggered.connect(self._on_restart_clicked)
        menu.addAction(action_restart)

        # 8. Exit
        action_exit = QAction("Exit", menu)
        action_exit.triggered.connect(self._on_exit_clicked)
        menu.addAction(action_exit)

        self.tray_icon.setContextMenu(menu)

    def set_state(self, state: str) -> None:
        """Update the visual tray icon and status action text for given state."""
        self.current_state = state.upper()
        self.tray_icon.setIcon(create_state_tray_icon(self.current_state))
        self.tray_icon.setToolTip(f"JARVIS Desktop Assistant ({self.current_state})")

        if hasattr(self, "action_status"):
            self.action_status.setText(f"Status: {self.current_state}")

        if self.current_state == "PAUSED":
            self.action_pause.setVisible(False)
            self.action_resume.setVisible(True)
        else:
            self.action_pause.setVisible(True)
            self.action_resume.setVisible(False)

        logger.debug(f"Tray icon state updated to: {self.current_state}", event="tray_state_changed")

    def show(self) -> None:
        """Display the tray icon in the Windows taskbar system tray."""
        self.tray_icon.show()
        logger.info("System tray icon displayed", event="tray_shown")

    def hide(self) -> None:
        self.tray_icon.hide()

    def show_message(self, title: str, message: str, is_error: bool = False) -> None:
        """Send a native Windows balloon notification."""
        if self.tray_icon.isVisible():
            icon_type = QSystemTrayIcon.MessageIcon.Critical if is_error else QSystemTrayIcon.MessageIcon.Information
            self.tray_icon.showMessage(title, message, icon_type, 4000)

    def _on_tray_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason in (QSystemTrayIcon.ActivationReason.Trigger, QSystemTrayIcon.ActivationReason.DoubleClick):
            self.open_requested.emit()

    def _on_open_clicked(self) -> None:
        self.open_requested.emit()

    def _on_pause_clicked(self) -> None:
        self.lifecycle.pause_listening()
        self.set_state("PAUSED")
        self.show_message("JARVIS", "JARVIS paused.")

    def _on_resume_clicked(self) -> None:
        self.lifecycle.resume_listening()
        self.set_state("READY")
        self.show_message("JARVIS", "JARVIS resumed.")

    def _on_restart_clicked(self) -> None:
        logger.info("User requested restart from tray", event="tray_restart")
        self.restart_requested.emit()

    def _on_exit_clicked(self) -> None:
        logger.info("User explicitly triggered Exit from tray menu", event="tray_exit")
        self.exit_requested.emit()
        self.lifecycle.shutdown()
