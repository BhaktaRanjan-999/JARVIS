"""Settings configuration dialog foundation."""

from typing import Optional
from PySide6.QtWidgets import (
    QDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)


class SettingsDialog(QDialog):
    """Settings modal dialog foundation."""

    def __init__(self, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.setWindowTitle("JARVIS Settings")
        self.resize(450, 320)
        self.setStyleSheet("""
            QDialog {
                background-color: #121824;
                color: #E2E8F0;
            }
            QLabel {
                color: #CBD5E1;
            }
            QLineEdit {
                background-color: #1E293B;
                border: 1px solid #334155;
                border-radius: 4px;
                padding: 6px;
                color: white;
            }
            QPushButton {
                background-color: #0284C7;
                color: white;
                border-radius: 6px;
                padding: 8px 16px;
            }
        """)

        layout = QVBoxLayout(self)
        form = QFormLayout()

        form.addRow("App Name:", QLabel("JARVIS Desktop"))
        form.addRow("Environment:", QLabel("Development"))
        form.addRow("Default Permission:", QLabel("SAFE_EXECUTE"))
        form.addRow("Database:", QLabel("SQLite (WAL enabled)"))
        layout.addLayout(form)

        layout.addStretch()

        btn_box = QHBoxLayout()
        btn_close = QPushButton("Close", self)
        btn_close.clicked.connect(self.accept)
        btn_box.addStretch()
        btn_box.addWidget(btn_close)
        layout.addLayout(btn_box)
