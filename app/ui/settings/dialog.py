"""Settings configuration dialog with Windows startup and window behavior toggles."""

from typing import TYPE_CHECKING, Optional
from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from app.logging import get_logger
from app.system.startup import WindowsStartupManager

if TYPE_CHECKING:
    from app.core.lifecycle import ApplicationLifecycle

logger = get_logger("ui.settings")


class SettingsDialog(QDialog):
    """Settings modal dialog managing application preferences, Windows startup, and tray behavior."""

    def __init__(self, lifecycle: Optional["ApplicationLifecycle"] = None, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.lifecycle = lifecycle
        self.settings = lifecycle.settings if lifecycle else None
        self.startup_manager = WindowsStartupManager(
            app_name=self.settings.app.name if self.settings else "JARVIS"
        )

        self.setWindowTitle("JARVIS Settings")
        self.resize(500, 380)
        self._apply_styling()
        self._init_ui()

    def _apply_styling(self) -> None:
        self.setStyleSheet("""
            QDialog {
                background-color: #0F172A;
                color: #E2E8F0;
                font-family: 'Segoe UI', sans-serif;
            }
            QLabel {
                color: #CBD5E1;
                font-size: 13px;
            }
            QLabel#headerLabel {
                font-size: 15px;
                font-weight: 700;
                color: #38BDF8;
                padding-bottom: 4px;
                border-bottom: 1px solid #1E293B;
            }
            QCheckBox {
                color: #F1F5F9;
                font-size: 13px;
                spacing: 8px;
            }
            QCheckBox::indicator {
                width: 18px;
                height: 18px;
                border-radius: 4px;
                border: 1px solid #475569;
                background-color: #1E293B;
            }
            QCheckBox::indicator:checked {
                background-color: #0284C7;
                border: 1px solid #38BDF8;
            }
            QPushButton {
                background-color: #0284C7;
                color: white;
                border-radius: 6px;
                padding: 8px 20px;
                font-weight: 600;
                font-size: 13px;
            }
            QPushButton:hover {
                background-color: #0369A1;
            }
        """)

    def _init_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(14)

        # 1. System Info Section
        lbl_info_hdr = QLabel("SYSTEM CONFIGURATION", self)
        lbl_info_hdr.setObjectName("headerLabel")
        layout.addWidget(lbl_info_hdr)

        form = QFormLayout()
        form.setSpacing(8)

        app_name = self.settings.app.name if self.settings else "JARVIS Desktop"
        env_name = self.settings.app.env if self.settings else "Development"
        perm_tier = self.settings.security.default_permission if self.settings else "SAFE_EXECUTE"

        form.addRow("Application:", QLabel(app_name))
        form.addRow("Environment:", QLabel(env_name))
        form.addRow("Default Permission:", QLabel(perm_tier))
        layout.addLayout(form)

        # 2. Windows Background & Startup Section
        lbl_bg_hdr = QLabel("WINDOWS BACKGROUND & BEHAVIOR", self)
        lbl_bg_hdr.setObjectName("headerLabel")
        layout.addWidget(lbl_bg_hdr)

        # Checkbox: Start with Windows
        self.chk_startup = QCheckBox("Start JARVIS automatically when Windows starts", self)
        self.chk_startup.setChecked(self.startup_manager.is_startup_enabled())
        self.chk_startup.toggled.connect(self._on_startup_toggled)
        layout.addWidget(self.chk_startup)

        # Checkbox: Close window to tray
        self.chk_close_tray = QCheckBox("Close window to system tray (keep running in background)", self)
        is_close_tray = getattr(self.settings.ui, "close_to_tray", True) if self.settings else True
        self.chk_close_tray.setChecked(is_close_tray)
        self.chk_close_tray.toggled.connect(self._on_close_tray_toggled)
        layout.addWidget(self.chk_close_tray)

        # Checkbox: Start minimized
        self.chk_start_min = QCheckBox("Start minimized to tray on launch", self)
        is_start_min = self.settings.app.start_minimized if self.settings else True
        self.chk_start_min.setChecked(is_start_min)
        self.chk_start_min.toggled.connect(self._on_start_min_toggled)
        layout.addWidget(self.chk_start_min)

        layout.addStretch()

        # Close button
        btn_box = QHBoxLayout()
        btn_close = QPushButton("Done", self)
        btn_close.clicked.connect(self.accept)
        btn_box.addStretch()
        btn_box.addWidget(btn_close)
        layout.addLayout(btn_box)

    def _on_startup_toggled(self, checked: bool) -> None:
        """Handle toggling Windows auto-startup registry entry."""
        if checked:
            self.startup_manager.enable_startup("--minimized")
        else:
            self.startup_manager.disable_startup()

        # Update setting in memory and database if available
        if self.settings:
            self.settings.app.auto_start = checked
            if self.lifecycle and self.lifecycle.container.settings_repo:
                self.lifecycle.container.settings_repo.set_setting("auto_start", checked)

    def _on_close_tray_toggled(self, checked: bool) -> None:
        """Handle toggling close to tray behavior."""
        if self.settings:
            self.settings.ui.close_to_tray = checked
            if self.lifecycle and self.lifecycle.container.settings_repo:
                self.lifecycle.container.settings_repo.set_setting("close_to_tray", checked)
        logger.info(f"Setting 'close_to_tray' updated: {checked}", event="setting_updated")

    def _on_start_min_toggled(self, checked: bool) -> None:
        """Handle toggling start minimized setting."""
        if self.settings:
            self.settings.app.start_minimized = checked
            if self.lifecycle and self.lifecycle.container.settings_repo:
                self.lifecycle.container.settings_repo.set_setting("start_minimized", checked)
        logger.info(f"Setting 'start_minimized' updated: {checked}", event="setting_updated")
