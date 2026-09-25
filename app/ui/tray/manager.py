"""Windows system tray foundation using PySide6 QSystemTrayIcon."""

from typing import TYPE_CHECKING, Optional
from PySide6.QtCore import Qt, QObject, Signal
from PySide6.QtGui import QAction, QColor, QFont, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import QMenu, QMessageBox, QSystemTrayIcon

from app.logging import get_logger

if TYPE_CHECKING:
    from app.core.lifecycle import ApplicationLifecycle

logger = get_logger("ui.tray")


def create_default_tray_icon() -> QIcon:
    """Procedurally create a crisp, high-DPI modern tech icon for the Windows system tray."""
    size = 64
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.GlobalColor.transparent)

    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)

    # Outer circle (cyan/blue JARVIS arc-reactor style)
    painter.setBrush(QColor(10, 25, 45))
    painter.setPen(QColor(0, 210, 255))
    painter.drawEllipse(4, 4, size - 8, size - 8)

    # Inner glowing ring
    painter.setBrush(QColor(0, 180, 255, 120))
    painter.setPen(QColor(0, 255, 230))
    painter.drawEllipse(16, 16, size - 32, size - 32)

    # Center core
    painter.setBrush(QColor(255, 255, 255))
    painter.setPen(Qt.PenStyle.NoPen)
    painter.drawEllipse(24, 24, size - 48, size - 48)

    painter.end()
    return QIcon(pixmap)


class SystemTrayManager(QObject):
    """Manages the Windows system tray icon, context menu, and desktop notifications."""

    open_requested = Signal()
    settings_requested = Signal()
    security_requested = Signal()
    skills_requested = Signal()
    diagnostics_requested = Signal()
    restart_requested = Signal()
    exit_requested = Signal()

    def __init__(self, lifecycle: "ApplicationLifecycle", parent: Optional[QObject] = None):
        super().__init__(parent)
        self.lifecycle = lifecycle
        self.tray_icon = QSystemTrayIcon(parent)
        self.tray_icon.setIcon(create_default_tray_icon())
        self.tray_icon.setToolTip("JARVIS Desktop Assistant")

        self._build_menu()
        self.tray_icon.activated.connect(self._on_tray_activated)

    def _build_menu(self) -> None:
        """Construct the Windows system tray context menu."""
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

        # Open JARVIS
        action_open = QAction("Open JARVIS", menu)
        font_bold = QFont()
        font_bold.setBold(True)
        action_open.setFont(font_bold)
        action_open.triggered.connect(self._on_open_clicked)
        menu.addAction(action_open)

        # Status item
        self.action_status = QAction(f"Status: {self.lifecycle.state.name}", menu)
        self.action_status.setEnabled(False)
        menu.addAction(self.action_status)

        menu.addSeparator()

        # Pause / Resume Listening
        self.action_pause = QAction("Pause Listening", menu)
        self.action_pause.triggered.connect(self._on_pause_clicked)
        menu.addAction(self.action_pause)

        self.action_resume = QAction("Resume Listening", menu)
        self.action_resume.triggered.connect(self._on_resume_clicked)
        self.action_resume.setVisible(False)
        menu.addAction(self.action_resume)

        menu.addSeparator()

        # Settings
        action_settings = QAction("Settings", menu)
        action_settings.triggered.connect(lambda: self.settings_requested.emit())
        menu.addAction(action_settings)

        # Security
        action_security = QAction("Security & Permissions", menu)
        action_security.triggered.connect(lambda: self.security_requested.emit())
        menu.addAction(action_security)

        # Skills / Tools
        action_skills = QAction("Skills & Tools", menu)
        action_skills.triggered.connect(lambda: self.skills_requested.emit())
        menu.addAction(action_skills)

        # Diagnostics
        action_diag = QAction("Diagnostics", menu)
        action_diag.triggered.connect(lambda: self.diagnostics_requested.emit())
        menu.addAction(action_diag)

        menu.addSeparator()

        # Restart
        action_restart = QAction("Restart", menu)
        action_restart.triggered.connect(self._on_restart_clicked)
        menu.addAction(action_restart)

        # Exit JARVIS
        action_exit = QAction("Exit JARVIS", menu)
        action_exit.triggered.connect(self._on_exit_clicked)
        menu.addAction(action_exit)

        self.tray_icon.setContextMenu(menu)

    def show(self) -> None:
        """Display the tray icon in the Windows taskbar system tray."""
        self.tray_icon.show()
        logger.info("System tray icon displayed", event="tray_shown")

    def hide(self) -> None:
        self.tray_icon.hide()

    def show_message(self, title: str, message: str) -> None:
        """Send a native Windows balloon notification."""
        if self.tray_icon.isVisible():
            self.tray_icon.showMessage(title, message, QSystemTrayIcon.MessageIcon.Information, 4000)

    def update_status(self, status_text: str) -> None:
        """Update display status in tray context menu."""
        if hasattr(self, "action_status"):
            self.action_status.setText(f"Status: {status_text}")

    def _on_tray_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason in (QSystemTrayIcon.ActivationReason.Trigger, QSystemTrayIcon.ActivationReason.DoubleClick):
            self.open_requested.emit()

    def _on_open_clicked(self) -> None:
        self.open_requested.emit()

    def _on_pause_clicked(self) -> None:
        self.lifecycle.pause_listening()
        self.action_pause.setVisible(False)
        self.action_resume.setVisible(True)
        self.update_status("PAUSED")
        self.show_message("JARVIS", "Voice and wake-word listening paused.")

    def _on_resume_clicked(self) -> None:
        self.lifecycle.resume_listening()
        self.action_pause.setVisible(True)
        self.action_resume.setVisible(False)
        self.update_status("READY")
        self.show_message("JARVIS", "Voice and wake-word listening resumed.")

    def _on_restart_clicked(self) -> None:
        logger.info("User requested restart from tray", event="tray_restart")
        self.restart_requested.emit()

    def _on_exit_clicked(self) -> None:
        logger.info("User explicitly triggered Exit JARVIS from tray menu", event="tray_exit")
        self.exit_requested.emit()
        self.lifecycle.shutdown()
