"""Memory and personalization management dialog for JARVIS."""

from typing import TYPE_CHECKING, Optional
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QHBoxLayout,
    QHeaderView,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from app.logging import get_logger
from app.memory.models import MemoryCategory

if TYPE_CHECKING:
    from app.core.lifecycle import ApplicationLifecycle

logger = get_logger("ui.memory")

CATEGORY_COLORS = {
    MemoryCategory.USER_PREFERENCE: "#10B981",  # Emerald Green
    MemoryCategory.USER_FACT: "#8B5CF6",        # Purple
    MemoryCategory.PROJECT: "#0EA5E9",          # Sky Blue
    MemoryCategory.DEVICE: "#F59E0B",           # Amber
    MemoryCategory.LOCATION_REFERENCE: "#06B6D4", # Cyan
    MemoryCategory.WORKFLOW: "#EC4899",         # Pink
    MemoryCategory.IMPORTANT_CONTEXT: "#EF4444",# Red
}


class MemoryManagerDialog(QDialog):
    """Management dialog for inspecting, searching, editing, and deleting long-term memories."""

    def __init__(self, lifecycle: Optional["ApplicationLifecycle"] = None, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.lifecycle = lifecycle
        self.manager = getattr(lifecycle.container, "memory_manager", None) if lifecycle else None
        self.settings = lifecycle.settings.memory if lifecycle else None

        self.setWindowTitle("JARVIS - Long-Term Memory & Personalization")
        self.resize(780, 520)
        self._apply_styling()
        self._init_ui()
        self.load_memories()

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
                font-size: 16px;
                font-weight: 700;
                color: #38BDF8;
                padding-bottom: 4px;
            }
            QLabel#statBadge {
                background-color: #1E293B;
                color: #38BDF8;
                border: 1px solid #334155;
                border-radius: 12px;
                padding: 4px 12px;
                font-size: 12px;
                font-weight: 600;
            }
            QCheckBox {
                color: #F1F5F9;
                font-size: 13px;
                spacing: 6px;
            }
            QCheckBox::indicator {
                width: 16px;
                height: 16px;
                border-radius: 4px;
                border: 1px solid #475569;
                background-color: #1E293B;
            }
            QCheckBox::indicator:checked {
                background-color: #0284C7;
                border: 1px solid #38BDF8;
            }
            QLineEdit, QComboBox {
                background-color: #1E293B;
                border: 1px solid #334155;
                border-radius: 6px;
                padding: 6px 10px;
                color: #F8FAFC;
                font-size: 13px;
            }
            QLineEdit:focus, QComboBox:focus {
                border: 1px solid #38BDF8;
            }
            QTableWidget {
                background-color: #0B0F19;
                border: 1px solid #1E293B;
                border-radius: 6px;
                gridline-color: #1E293B;
                color: #F8FAFC;
                font-size: 12px;
            }
            QTableWidget::item:selected {
                background-color: #1E3A5F;
            }
            QHeaderView::section {
                background-color: #1E293B;
                color: #94A3B8;
                border: none;
                padding: 6px 8px;
                font-weight: 600;
                font-size: 11px;
            }
            QPushButton {
                background-color: #0284C7;
                color: white;
                border-radius: 6px;
                padding: 7px 16px;
                font-weight: 600;
                font-size: 12px;
            }
            QPushButton:hover {
                background-color: #0369A1;
            }
            QPushButton#dangerButton {
                background-color: #DC2626;
            }
            QPushButton#dangerButton:hover {
                background-color: #B91C1C;
            }
            QPushButton#secondaryButton {
                background-color: #1E293B;
                border: 1px solid #334155;
                color: #CBD5E1;
            }
            QPushButton#secondaryButton:hover {
                background-color: #334155;
            }
        """)

    def _init_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 16, 20, 16)
        layout.setSpacing(12)

        # Header bar
        header_layout = QHBoxLayout()
        lbl_header = QLabel("MEMORY & PERSONALIZATION", self)
        lbl_header.setObjectName("headerLabel")
        header_layout.addWidget(lbl_header)

        header_layout.addStretch()

        self.stat_badge = QLabel("0 Memories", self)
        self.stat_badge.setObjectName("statBadge")
        header_layout.addWidget(self.stat_badge)
        layout.addLayout(header_layout)

        # Toggles row
        toggles_layout = QHBoxLayout()
        self.chk_enabled = QCheckBox("Enable Long-Term Memory", self)
        if self.settings:
            self.chk_enabled.setChecked(self.settings.enabled)
        self.chk_enabled.toggled.connect(self._on_enabled_toggled)
        toggles_layout.addWidget(self.chk_enabled)

        self.chk_auto_extract = QCheckBox("Auto-Extract Preferences", self)
        if self.settings:
            self.chk_auto_extract.setChecked(self.settings.auto_extract)
        self.chk_auto_extract.toggled.connect(self._on_auto_extract_toggled)
        toggles_layout.addWidget(self.chk_auto_extract)

        toggles_layout.addStretch()
        layout.addLayout(toggles_layout)

        # Search & Filter row
        filter_layout = QHBoxLayout()
        self.search_input = QLineEdit(self)
        self.search_input.setPlaceholderText("Search stored memories by keyword...")
        self.search_input.textChanged.connect(self._on_filter_changed)
        filter_layout.addWidget(self.search_input, stretch=2)

        self.category_combo = QComboBox(self)
        self.category_combo.addItem("All Categories", None)
        for cat in MemoryCategory:
            self.category_combo.addItem(cat.value.replace("_", " ").title(), cat)
        self.category_combo.currentIndexChanged.connect(self._on_filter_changed)
        filter_layout.addWidget(self.category_combo, stretch=1)

        btn_refresh = QPushButton("Refresh", self)
        btn_refresh.setObjectName("secondaryButton")
        btn_refresh.clicked.connect(self.load_memories)
        filter_layout.addWidget(btn_refresh)
        layout.addLayout(filter_layout)

        # Memory Table
        self.table = QTableWidget(self)
        self.table.setColumnCount(5)
        self.table.setHorizontalHeaderLabels(["Key", "Category", "Content", "Importance", "Source"])
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(4, QHeaderView.ResizeMode.ResizeToContents)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        layout.addWidget(self.table)

        # Bottom Actions Bar
        actions_layout = QHBoxLayout()
        btn_add = QPushButton("Add Memory...", self)
        btn_add.clicked.connect(self._on_add_clicked)
        actions_layout.addWidget(btn_add)

        btn_delete = QPushButton("Delete Selected", self)
        btn_delete.setObjectName("secondaryButton")
        btn_delete.clicked.connect(self._on_delete_clicked)
        actions_layout.addWidget(btn_delete)

        btn_clear = QPushButton("Clear All", self)
        btn_clear.setObjectName("dangerButton")
        btn_clear.clicked.connect(self._on_clear_clicked)
        actions_layout.addWidget(btn_clear)

        actions_layout.addStretch()

        btn_close = QPushButton("Close", self)
        btn_close.setObjectName("secondaryButton")
        btn_close.clicked.connect(self.accept)
        actions_layout.addWidget(btn_close)

        layout.addLayout(actions_layout)

    def load_memories(self) -> None:
        """Fetch and populate memories from memory manager into table."""
        if not self.manager:
            return

        query = self.search_input.text().strip()
        selected_cat = self.category_combo.currentData()

        if query:
            items = self.manager.search(query, category=selected_cat, limit=100)
        else:
            items = self.manager.review(category=selected_cat, limit=100)

        self.table.setRowCount(len(items))
        for row_idx, item in enumerate(items):
            # Key
            key_item = QTableWidgetItem(item.key)
            self.table.setItem(row_idx, 0, key_item)

            # Category with visual color
            cat_item = QTableWidgetItem(item.category.value)
            cat_color = CATEGORY_COLORS.get(item.category, "#94A3B8")
            cat_item.setForeground(Qt.GlobalColor.white)
            self.table.setItem(row_idx, 1, cat_item)

            # Content
            content_item = QTableWidgetItem(item.content)
            self.table.setItem(row_idx, 2, content_item)

            # Importance
            imp_item = QTableWidgetItem(f"{item.importance:.2f}")
            imp_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            self.table.setItem(row_idx, 3, imp_item)

            # Source
            src_item = QTableWidgetItem(item.source)
            src_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            self.table.setItem(row_idx, 4, src_item)

        total_active = len(self.manager.review(limit=500))
        self.stat_badge.setText(f"{total_active} Memories Active")

    def _on_filter_changed(self) -> None:
        self.load_memories()

    def _on_enabled_toggled(self, checked: bool) -> None:
        if self.settings:
            self.settings.enabled = checked
            self.load_memories()

    def _on_auto_extract_toggled(self, checked: bool) -> None:
        if self.settings:
            self.settings.auto_extract = checked

    def _on_add_clicked(self) -> None:
        if not self.manager:
            return
        fact, ok = QInputDialog.getText(self, "Add Memory", "Enter fact or preference to remember:")
        if ok and fact.strip():
            success, msg, _ = self.manager.remember(
                key=self.manager.extractor.generate_semantic_key(
                    fact, self.manager.extractor.classify_category(fact)
                ),
                content=fact.strip(),
                category=self.manager.extractor.classify_category(fact),
                source="user_ui",
            )
            if not success:
                QMessageBox.warning(self, "Memory Notice", msg)
            self.load_memories()

    def _on_delete_clicked(self) -> None:
        if not self.manager:
            return
        selected_rows = self.table.selectionModel().selectedRows()
        if not selected_rows:
            QMessageBox.information(self, "Selection Required", "Please select a memory row to delete.")
            return

        row = selected_rows[0].row()
        key_item = self.table.item(row, 0)
        if not key_item:
            return

        key = key_item.text()
        self.manager.forget(key)
        self.load_memories()

    def _on_clear_clicked(self) -> None:
        if not self.manager:
            return
        confirm = QMessageBox.question(
            self,
            "Confirm Clear All",
            "Are you sure you want to deactivate ALL stored memories?\nThis action will clear all personalized context.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if confirm == QMessageBox.StandardButton.Yes:
            all_items = self.manager.review(limit=1000)
            for item in all_items:
                self.manager.store.delete(item.key)
            self.load_memories()
