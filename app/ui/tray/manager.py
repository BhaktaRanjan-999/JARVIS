"""Windows system tray manager with state indicators and desktop notifications."""

from typing import TYPE_CHECKING, Optional
from PySide6.QtCore import Qt, QObject, Signal
from PySide6.QtGui import QAction, QColor, QFont, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import QMenu, QSystemTrayIcon

from app.logging import get_logger
from app.voice.states import VoiceState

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

    elif norm_state in ("LISTENING", "LISTENING_FOR_WAKEWORD"):
        # Vibrant Emerald Green listening indicator
        painter.setBrush(QColor(6, 40, 25))
        painter.setPen(QColor(16, 185, 129))
        painter.drawEllipse(4, 4, size - 8, size - 8)

        painter.setBrush(QColor(52, 211, 153, 160))
        painter.setPen(QColor(110, 231, 183))
        painter.drawEllipse(16, 16, size - 32, size - 32)

        painter.setBrush(QColor(255, 255, 255))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawEllipse(24, 24, size - 48, size - 48)

    elif norm_state == "PROCESSING":
        # Amber / Gold thinking / processing indicator
        painter.setBrush(QColor(40, 25, 10))
        painter.setPen(QColor(245, 158, 11))
        painter.drawEllipse(4, 4, size - 8, size - 8)

        painter.setBrush(QColor(251, 191, 36, 160))
        painter.setPen(QColor(252, 211, 77))
        painter.drawEllipse(16, 16, size - 32, size - 32)

        painter.setBrush(QColor(255, 255, 255))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawEllipse(24, 24, size - 48, size - 48)

    elif norm_state == "SPEAKING":
        # Vibrant Purple / Violet vocalizing indicator
        painter.setBrush(QColor(30, 15, 50))
        painter.setPen(QColor(139, 92, 246))
        painter.drawEllipse(4, 4, size - 8, size - 8)

        painter.setBrush(QColor(192, 132, 252, 160))
        painter.setPen(QColor(216, 180, 254))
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
    memories_requested = Signal()
    automations_requested = Signal()
    developer_requested = Signal()
    vision_requested = Signal()
    plugins_requested = Signal()
    diagnostics_requested = Signal()
    restart_requested = Signal()
    exit_requested = Signal()

    def __init__(self, lifecycle: "ApplicationLifecycle", parent: Optional[QObject] = None):
        super().__init__(parent)
        self.lifecycle = lifecycle
        self.settings = getattr(lifecycle, "settings", None)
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

        # 2b. Voice Status
        self.action_voice = QAction("Voice: Standby", menu)
        self.action_voice.setEnabled(False)
        menu.addAction(self.action_voice)

        # 2c. Start Listening
        self.action_start_listening = QAction("Start Listening", menu)
        self.action_start_listening.triggered.connect(self._on_start_listening_clicked)
        menu.addAction(self.action_start_listening)

        # 2d. Pause Listening / Resume Listening
        self.action_pause_listening = QAction("Pause Listening", menu)
        self.action_pause_listening.triggered.connect(self._on_pause_listening_clicked)
        menu.addAction(self.action_pause_listening)

        self.action_resume_listening = QAction("Resume Listening", menu)
        self.action_resume_listening.triggered.connect(self._on_resume_listening_clicked)
        self.action_resume_listening.setVisible(False)
        menu.addAction(self.action_resume_listening)

        # 2e. Interrupt Speech (visible when speaking)
        self.action_interrupt = QAction("Interrupt Speech", menu)
        self.action_interrupt.triggered.connect(self._on_interrupt_clicked)
        self.action_interrupt.setVisible(False)
        menu.addAction(self.action_interrupt)

        menu.addSeparator()

        # Hardware & Voice Diagnostics
        self.action_test_mic = QAction("Test Microphone", menu)
        self.action_test_mic.triggered.connect(self._on_test_mic_clicked)
        menu.addAction(self.action_test_mic)

        self.action_test_speaker = QAction("Test Speaker", menu)
        self.action_test_speaker.triggered.connect(self._on_test_speaker_clicked)
        menu.addAction(self.action_test_speaker)

        self.action_voice_settings = QAction("Voice Settings", menu)
        self.action_voice_settings.triggered.connect(lambda: self.settings_requested.emit())
        menu.addAction(self.action_voice_settings)

        # Wake-word toggle
        wakeword_enabled = getattr(self.settings.wakeword, "enabled", False)
        self.action_toggle_wakeword = QAction("Disable Wake Word" if wakeword_enabled else "Enable Wake Word", menu)
        self.action_toggle_wakeword.triggered.connect(self._on_toggle_wakeword_clicked)
        menu.addAction(self.action_toggle_wakeword)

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

        # 5. Settings & Memories
        action_settings = QAction("Settings", menu)
        action_settings.triggered.connect(lambda: self.settings_requested.emit())
        menu.addAction(action_settings)

        action_memories = QAction("Memories...", menu)
        action_memories.triggered.connect(lambda: self.memories_requested.emit())
        menu.addAction(action_memories)

        action_automations = QAction("Tasks & Automations...", menu)
        action_automations.triggered.connect(lambda: self.automations_requested.emit())
        menu.addAction(action_automations)

        action_developer = QAction("Developer Workspace...", menu)
        action_developer.triggered.connect(lambda: self.developer_requested.emit())
        menu.addAction(action_developer)

        action_vision = QAction("Vision & Screen...", menu)
        action_vision.triggered.connect(lambda: self.vision_requested.emit())
        menu.addAction(action_vision)

        action_plugins = QAction("Plugins & Skills...", menu)
        action_plugins.triggered.connect(lambda: self.plugins_requested.emit())
        menu.addAction(action_plugins)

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

    def set_voice_state(self, voice_state: VoiceState) -> None:
        """Update voice status display in system tray context menu and tooltip."""
        display = voice_state.display_name()
        if hasattr(self, "action_voice"):
            self.action_voice.setText(f"Voice: {display}")

        if hasattr(self, "action_interrupt"):
            self.action_interrupt.setVisible(voice_state == VoiceState.SPEAKING)

        if hasattr(self, "action_pause_listening") and hasattr(self, "action_resume_listening"):
            is_paused = (voice_state == VoiceState.PAUSED)
            self.action_pause_listening.setVisible(not is_paused)
            self.action_resume_listening.setVisible(is_paused)

        # Reflect voice state directly on tray icon
        if voice_state in (VoiceState.LISTENING, VoiceState.PROCESSING, VoiceState.SPEAKING, VoiceState.PAUSED, VoiceState.ERROR):
            self.tray_icon.setIcon(create_state_tray_icon(voice_state.name))
        else:
            self.tray_icon.setIcon(create_state_tray_icon(self.current_state))

        self.tray_icon.setToolTip(f"JARVIS Desktop Assistant ({self.current_state} | {display})")
        logger.debug(f"Tray voice state updated: {voice_state.name}", event="tray_voice_state_changed")

    def _on_start_listening_clicked(self) -> None:
        """Trigger wake and active listening from tray menu."""
        logger.info("Start listening requested from tray menu", event="tray_start_listening")
        if self.lifecycle.container.voice_orchestrator:
            self.lifecycle.container.voice_orchestrator.trigger_wake()
            self.show_message("JARVIS", "Listening for your voice command...")

    def _on_pause_listening_clicked(self) -> None:
        """Pause voice pipeline from tray menu."""
        logger.info("Pause listening requested from tray menu", event="tray_pause_listening")
        if self.lifecycle.container.voice_orchestrator:
            self.lifecycle.container.voice_orchestrator.pause()
            self.show_message("JARVIS", "Voice listening paused.")

    def _on_resume_listening_clicked(self) -> None:
        """Resume voice pipeline from tray menu."""
        logger.info("Resume listening requested from tray menu", event="tray_resume_listening")
        if self.lifecycle.container.voice_orchestrator:
            self.lifecycle.container.voice_orchestrator.resume()
            self.show_message("JARVIS", "Voice listening resumed.")

    def _on_test_mic_clicked(self) -> None:
        """Run microphone hardware diagnostic check."""
        logger.info("Test microphone triggered from tray", event="tray_test_mic")
        if self.lifecycle.container.voice_orchestrator:
            res = self.lifecycle.container.voice_orchestrator.test_microphone()
            if res.get("success"):
                dev_count = res.get("devices_found", 0)
                self.show_message("Microphone Test", f"Microphone operational. Detected {dev_count} capture device(s).")
            else:
                self.show_message("Microphone Test", f"Microphone unavailable: {res.get('error')}", is_error=True)
        else:
            self.show_message("Microphone Test", "Voice orchestrator not initialized.")

    def _on_test_speaker_clicked(self) -> None:
        """Run speaker audio synthesis diagnostic test."""
        logger.info("Test speaker triggered from tray", event="tray_test_speaker")
        if self.lifecycle.container.voice_orchestrator:
            res = self.lifecycle.container.voice_orchestrator.test_speaker()
            if res.get("success"):
                self.show_message("Speaker Test", "Speaker diagnostic sound initiated.")
            else:
                self.show_message("Speaker Test", f"Speaker unavailable: {res.get('error')}", is_error=True)
        else:
            self.show_message("Speaker Test", "Voice orchestrator not initialized.")

    def _on_toggle_wakeword_clicked(self) -> None:
        """Toggle background wake-word listening on or off."""
        curr = getattr(self.settings.wakeword, "enabled", False)
        new_state = not curr
        self.settings.wakeword.enabled = new_state
        if self.lifecycle.container.wakeword_service:
            if new_state:
                self.lifecycle.container.wakeword_service.start()
            else:
                self.lifecycle.container.wakeword_service.stop()
        if hasattr(self, "action_toggle_wakeword"):
            self.action_toggle_wakeword.setText("Disable Wake Word" if new_state else "Enable Wake Word")
        status_msg = "Wake-word listening enabled." if new_state else "Wake-word listening disabled."
        self.show_message("JARVIS", status_msg)
        logger.info(f"Wake word toggled from tray: {new_state}", event="tray_wakeword_toggled")

    def _on_interrupt_clicked(self) -> None:
        """Handle interrupt speech clicked from tray menu."""
        logger.info("Interrupt speech requested from tray menu.", event="tray_interrupt_clicked")
        if self.lifecycle.container.voice_orchestrator:
            self.lifecycle.container.voice_orchestrator.interrupt_speech()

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
