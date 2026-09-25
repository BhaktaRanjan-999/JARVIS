"""Main desktop user interface window for JARVIS using PySide6."""

from typing import TYPE_CHECKING, Optional
from PySide6.QtCore import Qt
from PySide6.QtGui import QCloseEvent, QFont
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSplitter,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from app.logging import get_logger

if TYPE_CHECKING:
    from app.core.lifecycle import ApplicationLifecycle

logger = get_logger("ui.window")


class MainWindow(QMainWindow):
    """Main desktop HUD window.

    Minimizes to Windows system tray on close instead of exiting application.
    """

    def __init__(self, lifecycle: "ApplicationLifecycle", parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.lifecycle = lifecycle
        self.settings = lifecycle.settings

        self.setWindowTitle(f"{self.settings.app.name} Desktop Assistant")
        self.resize(self.settings.ui.window_width, self.settings.ui.window_height)

        if self.settings.ui.always_on_top:
            self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, True)
        self.setWindowOpacity(self.settings.ui.opacity)

        self._apply_styling()
        self._init_ui()

    def _apply_styling(self) -> None:
        """Apply modern dark-mode stylesheet."""
        self.setStyleSheet("""
            QMainWindow {
                background-color: #0B0F19;
            }
            QWidget {
                color: #E2E8F0;
                font-family: 'Segoe UI', -apple-system, sans-serif;
            }
            QFrame#headerFrame {
                background-color: #121A2A;
                border-bottom: 1px solid #1E293B;
                padding: 10px;
            }
            QLabel#titleLabel {
                font-size: 18px;
                font-weight: 700;
                color: #38BDF8;
                letter-spacing: 2px;
            }
            QLabel#statusBadge {
                background-color: #0F2E28;
                color: #34D399;
                border: 1px solid #059669;
                border-radius: 12px;
                padding: 3px 10px;
                font-size: 11px;
                font-weight: 600;
            }
            QLabel#securityBadge {
                background-color: #1E293B;
                color: #94A3B8;
                border: 1px solid #334155;
                border-radius: 12px;
                padding: 3px 10px;
                font-size: 11px;
            }
            QTextEdit#chatDisplay {
                background-color: #0F172A;
                border: 1px solid #1E293B;
                border-radius: 8px;
                padding: 12px;
                font-size: 13px;
                line-height: 1.4;
            }
            QLineEdit#inputField {
                background-color: #1E293B;
                border: 1px solid #334155;
                border-radius: 8px;
                padding: 10px 14px;
                color: #F8FAFC;
                font-size: 13px;
            }
            QLineEdit#inputField:focus {
                border: 1px solid #38BDF8;
            }
            QPushButton {
                background-color: #0284C7;
                color: #FFFFFF;
                border: none;
                border-radius: 8px;
                padding: 10px 18px;
                font-weight: 600;
                font-size: 13px;
            }
            QPushButton:hover {
                background-color: #0369A1;
            }
            QPushButton:pressed {
                background-color: #075985;
            }
            QPushButton#secondaryButton {
                background-color: #1E293B;
                border: 1px solid #334155;
                color: #CBD5E1;
            }
            QPushButton#secondaryButton:hover {
                background-color: #334155;
                color: #F8FAFC;
            }
            QFrame#sidebarFrame {
                background-color: #0D1322;
                border-right: 1px solid #1E293B;
            }
        """)

    def _init_ui(self) -> None:
        central_widget = QWidget(self)
        self.setCentralWidget(central_widget)
        main_layout = QVBoxLayout(central_widget)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        # 1. Header Frame
        header = QFrame(self)
        header.setObjectName("headerFrame")
        header_layout = QHBoxLayout(header)
        header_layout.setContentsMargins(16, 8, 16, 8)

        self.title_label = QLabel("J.A.R.V.I.S.", header)
        self.title_label.setObjectName("titleLabel")
        header_layout.addWidget(self.title_label)

        header_layout.addStretch()

        self.status_badge = QLabel("STATUS: ONLINE", header)
        self.status_badge.setObjectName("statusBadge")
        header_layout.addWidget(self.status_badge)

        self.security_badge = QLabel(f"SECURITY: {self.settings.security.default_permission}", header)
        self.security_badge.setObjectName("securityBadge")
        header_layout.addWidget(self.security_badge)

        main_layout.addWidget(header)

        # 2. Body Splitter (Sidebar + Main Chat Area)
        splitter = QSplitter(Qt.Orientation.Horizontal)

        # Sidebar
        sidebar = QFrame(splitter)
        sidebar.setObjectName("sidebarFrame")
        sidebar.setFixedWidth(200)
        sidebar_layout = QVBoxLayout(sidebar)
        sidebar_layout.setContentsMargins(12, 16, 12, 16)
        sidebar_layout.setSpacing(10)

        lbl_quick = QLabel("QUICK TOOLS", sidebar)
        lbl_quick.setStyleSheet("font-size: 11px; font-weight: 700; color: #64748B; letter-spacing: 1px;")
        sidebar_layout.addWidget(lbl_quick)

        btn_sysinfo = QPushButton("System Info", sidebar)
        btn_sysinfo.setObjectName("secondaryButton")
        btn_sysinfo.clicked.connect(self._run_system_info)
        sidebar_layout.addWidget(btn_sysinfo)

        btn_echo = QPushButton("Echo Test", sidebar)
        btn_echo.setObjectName("secondaryButton")
        btn_echo.clicked.connect(self._run_echo_test)
        sidebar_layout.addWidget(btn_echo)

        btn_diag = QPushButton("Diagnostics", sidebar)
        btn_diag.setObjectName("secondaryButton")
        btn_diag.clicked.connect(self._run_diagnostics)
        sidebar_layout.addWidget(btn_diag)

        sidebar_layout.addStretch()

        btn_hide = QPushButton("Hide to Tray", sidebar)
        btn_hide.setObjectName("secondaryButton")
        btn_hide.clicked.connect(self.hide)
        sidebar_layout.addWidget(btn_hide)

        splitter.addWidget(sidebar)

        # Main Chat / Exchange area
        chat_container = QWidget(splitter)
        chat_layout = QVBoxLayout(chat_container)
        chat_layout.setContentsMargins(16, 16, 16, 16)
        chat_layout.setSpacing(12)

        self.chat_display = QTextEdit(chat_container)
        self.chat_display.setObjectName("chatDisplay")
        self.chat_display.setReadOnly(True)
        chat_layout.addWidget(self.chat_display)

        # Input Bar
        input_layout = QHBoxLayout()
        input_layout.setSpacing(8)

        self.input_field = QLineEdit(chat_container)
        self.input_field.setObjectName("inputField")
        self.input_field.setPlaceholderText("Ask JARVIS or type a command... (Press Enter)")
        self.input_field.returnPressed.connect(self._on_send_clicked)
        input_layout.addWidget(self.input_field)

        self.btn_send = QPushButton("Send", chat_container)
        self.btn_send.clicked.connect(self._on_send_clicked)
        input_layout.addWidget(self.btn_send)

        chat_layout.addLayout(input_layout)
        splitter.addWidget(chat_container)
        splitter.setStretchFactor(1, 1)

        main_layout.addWidget(splitter)

        # Welcome message
        self.append_system_message("JARVIS desktop foundation initialized. Ready in background.")

    def append_system_message(self, text: str) -> None:
        """Add system status line to the conversation view."""
        self.chat_display.append(f"<span style='color: #64748B;'>[SYSTEM] {text}</span><br>")

    def append_chat(self, role: str, message: str) -> None:
        """Append user or assistant message with distinct styling."""
        if role.lower() == "user":
            formatted = f"<div style='margin-bottom: 8px;'><b style='color: #38BDF8;'>USER:</b> {message}</div>"
        else:
            formatted = f"<div style='margin-bottom: 8px;'><b style='color: #34D399;'>JARVIS:</b> {message}</div>"
        self.chat_display.append(formatted)

    def _on_send_clicked(self) -> None:
        text = self.input_field.text().strip()
        if not text:
            return

        self.input_field.clear()
        self.append_chat("user", text)

        # Process with AI Provider / Brain Service
        try:
            ai_provider = self.lifecycle.container.ai_provider
            if ai_provider:
                from app.ai.models import ChatMessage
                tools = self.lifecycle.container.tool_registry.get_function_declarations()
                resp = ai_provider.generate([ChatMessage(role="user", content=text)], tools=tools)
                reply = resp.content or "Command processed."
                self.append_chat("assistant", reply)
            else:
                self.append_chat("assistant", "AI provider not available.")
        except Exception as e:
            self.append_system_message(f"Error handling query: {e}")

    def _run_system_info(self) -> None:
        result = self.lifecycle.container.tool_registry.execute_tool(
            "system_info",
            arguments={"include_python": True},
            security_manager=self.lifecycle.container.security_manager,
        )
        if result.success:
            self.append_system_message(f"System Info Result:\n{result.data}")
        else:
            self.append_system_message(f"System Info Failed: {result.error}")

    def _run_echo_test(self) -> None:
        result = self.lifecycle.container.tool_registry.execute_tool(
            "echo",
            arguments={"message": "Echo check OK", "repeat": 2},
            security_manager=self.lifecycle.container.security_manager,
        )
        if result.success:
            self.append_system_message(f"Echo Result: {result.data}")
        else:
            self.append_system_message(f"Echo Failed: {result.error}")

    def _run_diagnostics(self) -> None:
        diag_lines = [f"{k.upper()}: {v}" for k, v in self.lifecycle.service_statuses.items()]
        self.append_system_message("Diagnostic Report:\n" + "\n".join(diag_lines))

    def minimize_to_tray(self) -> None:
        """Explicitly minimize the main window to the Windows system tray."""
        self.hide()
        if self.lifecycle.container.tray_manager:
            self.lifecycle.container.tray_manager.show_message(
                "JARVIS",
                "JARVIS is minimized in the system tray.",
            )
        logger.info("Main window minimized to tray", event="window_minimize_to_tray")

    def restore_from_tray(self) -> None:
        """Restore and focus the main window from the Windows system tray."""
        self.show_and_activate()
        logger.info("Main window restored from tray", event="window_restore_from_tray")

    def exit_app(self) -> None:
        """Explicitly exit JARVIS application completely."""
        logger.info("Exit requested from main window", event="window_exit_app")
        self.lifecycle.shutdown()

    def show_and_activate(self) -> None:
        """Bring window to foreground and focus."""
        if self.isMinimized():
            self.showNormal()
        self.show()
        self.raise_()
        self.activateWindow()

    def closeEvent(self, event: QCloseEvent) -> None:
        """Handle window close event: minimize to tray or quit depending on settings."""
        if getattr(self.settings.ui, "close_to_tray", True):
            event.ignore()
            self.minimize_to_tray()
        else:
            event.accept()
            logger.info("Main window closed, close_to_tray disabled. Shutting down JARVIS.", event="window_close_shutdown")
            self.lifecycle.shutdown()
