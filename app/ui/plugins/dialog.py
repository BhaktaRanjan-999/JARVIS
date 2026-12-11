"""PySide6 Management Dialog for Plugins, Skills, and External Integrations (Phase 14)."""

from typing import TYPE_CHECKING, Optional

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QTabWidget,
    QTableWidget,
    QTableWidgetItem,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from app.logging import get_logger

if TYPE_CHECKING:
    from app.core.lifecycle import ApplicationLifecycle

logger = get_logger("ui.plugins")


class PluginManagerDialog(QDialog):
    """Management dialog providing graphical control of installed plugins, secrets, and external integrations."""

    def __init__(self, lifecycle: Optional["ApplicationLifecycle"] = None, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.lifecycle = lifecycle
        container = lifecycle.container if lifecycle else None

        self.plugin_manager = getattr(container, "plugin_manager", None)
        self.media_provider = getattr(container, "media_provider", None)
        self.companion_manager = getattr(container, "companion_manager", None)

        self.setWindowTitle("JARVIS - Plugins & External Integrations")
        self.resize(960, 640)
        self._apply_styling()
        self._init_ui()
        self.refresh_plugins()

    def _apply_styling(self) -> None:
        self.setStyleSheet("""
            QDialog {
                background-color: #12151c;
                color: #e0e4ed;
                font-family: 'Segoe UI', Tahoma, sans-serif;
            }
            QLabel {
                color: #cbd2e1;
            }
            QTabWidget::pane {
                border: 1px solid #232938;
                background: #171b24;
                border-radius: 6px;
            }
            QTabBar::tab {
                background: #1b202c;
                color: #8c97ad;
                padding: 8px 16px;
                margin-right: 2px;
                border-top-left-radius: 4px;
                border-top-right-radius: 4px;
            }
            QTabBar::tab:selected {
                background: #232938;
                color: #4da3ff;
                font-weight: bold;
            }
            QPushButton {
                background-color: #212838;
                color: #e0e4ed;
                border: 1px solid #313b52;
                border-radius: 4px;
                padding: 6px 14px;
                font-weight: 500;
            }
            QPushButton:hover {
                background-color: #2a344a;
                border-color: #4da3ff;
            }
            QPushButton:pressed {
                background-color: #1a202c;
            }
            QTableWidget {
                background-color: #131720;
                color: #e0e4ed;
                border: 1px solid #232938;
                border-radius: 4px;
                gridline-color: #1f2533;
                selection-background-color: #243049;
            }
            QHeaderView::section {
                background-color: #191e2b;
                color: #9ab0d3;
                padding: 6px;
                border: 1px solid #232938;
                font-weight: bold;
            }
            QTextEdit, QLineEdit {
                background-color: #131720;
                color: #e0e4ed;
                border: 1px solid #232938;
                border-radius: 4px;
                padding: 6px;
            }
        """)

    def _init_ui(self) -> None:
        main_layout = QVBoxLayout(self)

        # Header Title and Subtitle
        header_layout = QHBoxLayout()
        title_box = QVBoxLayout()
        title_lbl = QLabel("<h2>Plugins & Skill Integrations</h2>")
        title_lbl.setStyleSheet("color: #4da3ff; margin-bottom: 0px;")
        desc_lbl = QLabel("Sandboxed extensibility, capability-gated tools, and third-party service adapters.")
        desc_lbl.setStyleSheet("color: #8c97ad; font-size: 12px;")
        title_box.addWidget(title_lbl)
        title_box.addWidget(desc_lbl)
        header_layout.addLayout(title_box)
        header_layout.addStretch()

        btn_rescan = QPushButton("Rescan Plugins")
        btn_rescan.clicked.connect(self._rescan_plugins)
        header_layout.addWidget(btn_rescan)
        main_layout.addLayout(header_layout)

        # Tabs
        self.tabs = QTabWidget(self)
        self.tab_plugins = self._create_plugins_tab()
        self.tab_details = self._create_details_tab()
        self.tab_config = self._create_config_tab()
        self.tab_integrations = self._create_integrations_tab()

        self.tabs.addTab(self.tab_plugins, "Installed Plugins")
        self.tabs.addTab(self.tab_details, "Plugin Details")
        self.tabs.addTab(self.tab_config, "Configuration & Secrets")
        self.tabs.addTab(self.tab_integrations, "External Integrations")
        main_layout.addWidget(self.tabs)

        # Footer
        footer_layout = QHBoxLayout()
        self.lbl_status = QLabel("Ready")
        self.lbl_status.setStyleSheet("color: #70819e; font-size: 11px;")
        footer_layout.addWidget(self.lbl_status)
        footer_layout.addStretch()

        btn_close = QPushButton("Close")
        btn_close.clicked.connect(self.close)
        footer_layout.addWidget(btn_close)
        main_layout.addLayout(footer_layout)

    # -------------------------------------------------------------------------
    # TAB 1: Installed Plugins Table
    # -------------------------------------------------------------------------
    def _create_plugins_tab(self) -> QWidget:
        widget = QWidget()
        layout = QVBoxLayout(widget)

        self.table_plugins = QTableWidget(0, 6)
        self.table_plugins.setHorizontalHeaderLabels(["Name", "ID", "Version", "State", "Health", "Tools"])
        self.table_plugins.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.table_plugins.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self.table_plugins.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        self.table_plugins.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        self.table_plugins.horizontalHeader().setSectionResizeMode(4, QHeaderView.ResizeMode.ResizeToContents)
        self.table_plugins.horizontalHeader().setSectionResizeMode(5, QHeaderView.ResizeMode.ResizeToContents)
        self.table_plugins.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table_plugins.itemSelectionChanged.connect(self._on_plugin_selected)
        layout.addWidget(self.table_plugins)

        # Controls bar
        btn_layout = QHBoxLayout()
        self.btn_enable = QPushButton("Enable Selected")
        self.btn_enable.clicked.connect(self._enable_selected)
        btn_layout.addWidget(self.btn_enable)

        self.btn_disable = QPushButton("Disable Selected")
        self.btn_disable.clicked.connect(self._disable_selected)
        btn_layout.addWidget(self.btn_disable)

        self.btn_restart = QPushButton("Restart Selected")
        self.btn_restart.clicked.connect(self._restart_selected)
        btn_layout.addWidget(self.btn_restart)

        btn_layout.addStretch()
        layout.addLayout(btn_layout)
        return widget

    # -------------------------------------------------------------------------
    # TAB 2: Plugin Details
    # -------------------------------------------------------------------------
    def _create_details_tab(self) -> QWidget:
        widget = QWidget()
        layout = QVBoxLayout(widget)

        self.txt_details = QTextEdit()
        self.txt_details.setReadOnly(True)
        self.txt_details.setPlaceholderText("Select a plugin from the Installed Plugins tab to inspect its manifest and capabilities.")
        layout.addWidget(self.txt_details)
        return widget

    # -------------------------------------------------------------------------
    # TAB 3: Configuration & Secrets
    # -------------------------------------------------------------------------
    def _create_config_tab(self) -> QWidget:
        widget = QWidget()
        layout = QVBoxLayout(widget)

        lbl_desc = QLabel("Isolated configuration parameters and secure credentials per plugin.")
        layout.addWidget(lbl_desc)

        form_layout = QHBoxLayout()
        self.inp_cfg_key = QLineEdit()
        self.inp_cfg_key.setPlaceholderText("Config Key (e.g. timeout)")
        form_layout.addWidget(self.inp_cfg_key)

        self.inp_cfg_val = QLineEdit()
        self.inp_cfg_val.setPlaceholderText("Config Value")
        form_layout.addWidget(self.inp_cfg_val)

        btn_set_cfg = QPushButton("Save Config")
        btn_set_cfg.clicked.connect(self._save_config)
        form_layout.addWidget(btn_set_cfg)
        layout.addLayout(form_layout)

        # Secret input row
        secret_layout = QHBoxLayout()
        self.inp_secret_key = QLineEdit()
        self.inp_secret_key.setPlaceholderText("Secret Key (e.g. api_token)")
        secret_layout.addWidget(self.inp_secret_key)

        self.inp_secret_val = QLineEdit()
        self.inp_secret_val.setEchoMode(QLineEdit.EchoMode.Password)
        self.inp_secret_val.setPlaceholderText("Secret Value (masked)")
        secret_layout.addWidget(self.inp_secret_val)

        btn_set_sec = QPushButton("Store Secret")
        btn_set_sec.clicked.connect(self._save_secret)
        secret_layout.addWidget(btn_set_sec)
        layout.addLayout(secret_layout)

        self.txt_config_view = QTextEdit()
        self.txt_config_view.setReadOnly(True)
        layout.addWidget(self.txt_config_view)
        return widget

    # -------------------------------------------------------------------------
    # TAB 4: External Integrations
    # -------------------------------------------------------------------------
    def _create_integrations_tab(self) -> QWidget:
        widget = QWidget()
        layout = QVBoxLayout(widget)

        self.txt_integrations = QTextEdit()
        self.txt_integrations.setReadOnly(True)
        layout.addWidget(self.txt_integrations)

        # Companion Pairing Action
        pairing_box = QHBoxLayout()
        self.inp_pair_name = QLineEdit()
        self.inp_pair_name.setPlaceholderText("Companion Device Name (e.g. Pixel 8)")
        pairing_box.addWidget(self.inp_pair_name)

        btn_pair = QPushButton("Pair Mobile Companion")
        btn_pair.clicked.connect(self._pair_companion)
        pairing_box.addWidget(btn_pair)
        layout.addLayout(pairing_box)

        self._refresh_integrations_text()
        return widget

    # -------------------------------------------------------------------------
    # UI Actions & Helpers
    # -------------------------------------------------------------------------
    def refresh_plugins(self) -> None:
        if not self.plugin_manager:
            self.lbl_status.setText("PluginManager not initialized.")
            return

        plugins = self.plugin_manager.list_plugins()
        self.table_plugins.setRowCount(len(plugins))

        for row, p in enumerate(plugins):
            item_name = QTableWidgetItem(p.name)
            item_id = QTableWidgetItem(p.id)
            item_ver = QTableWidgetItem(p.version)
            item_state = QTableWidgetItem(p.state.value)
            item_health = QTableWidgetItem(p.health.value)
            item_tools = QTableWidgetItem(str(len(p.tools)))

            # State coloring
            if p.state.is_active:
                item_state.setForeground(Qt.GlobalColor.green)
            elif p.state.value == "FAILED":
                item_state.setForeground(Qt.GlobalColor.red)
            else:
                item_state.setForeground(Qt.GlobalColor.gray)

            self.table_plugins.setItem(row, 0, item_name)
            self.table_plugins.setItem(row, 1, item_id)
            self.table_plugins.setItem(row, 2, item_ver)
            self.table_plugins.setItem(row, 3, item_state)
            self.table_plugins.setItem(row, 4, item_health)
            self.table_plugins.setItem(row, 5, item_tools)

        self.lbl_status.setText(f"Loaded {len(plugins)} plugin(s).")
        self._refresh_integrations_text()

    def _get_selected_plugin_id(self) -> Optional[str]:
        selected_rows = self.table_plugins.selectionModel().selectedRows()
        if not selected_rows:
            return None
        row = selected_rows[0].row()
        return self.table_plugins.item(row, 1).text()

    def _on_plugin_selected(self) -> None:
        plugin_id = self._get_selected_plugin_id()
        if not plugin_id or not self.plugin_manager:
            return

        info = self.plugin_manager.get_plugin_info(plugin_id)
        if not info:
            return

        lines = [
            f"=== Plugin: {info.name} ===",
            f"ID: {info.id}",
            f"Version: {info.version}",
            f"Author: {info.author}",
            f"State: {info.state.value}",
            f"Health: {info.health.value}",
            f"Description: {info.description}",
            "",
            f"Declared Capabilities: {', '.join(info.capabilities) or 'None'}",
            f"Declared Permissions: {', '.join(info.permissions)}",
            f"Registered Tools: {', '.join(info.tools) or 'None'}",
            f"Subscribed Events: {', '.join(info.event_subscriptions) or 'None'}",
        ]
        if info.last_error:
            lines.append(f"\nLast Error: {info.last_error}")

        self.txt_details.setText("\n".join(lines))

        # Update config view
        configs = self.plugin_manager.config_manager.get_all_plugin_configs(plugin_id)
        cfg_lines = [f"Configuration for '{plugin_id}':"]
        for k, v in configs.items():
            cfg_lines.append(f"• {k} = {v}")
        self.txt_config_view.setText("\n".join(cfg_lines) if configs else f"No custom config for '{plugin_id}'.")

    def _rescan_plugins(self) -> None:
        if self.plugin_manager:
            self.plugin_manager.discover_plugins()
            self.refresh_plugins()

    def _enable_selected(self) -> None:
        pid = self._get_selected_plugin_id()
        if pid and self.plugin_manager:
            self.plugin_manager.enable_plugin(pid)
            self.refresh_plugins()

    def _disable_selected(self) -> None:
        pid = self._get_selected_plugin_id()
        if pid and self.plugin_manager:
            self.plugin_manager.disable_plugin(pid)
            self.refresh_plugins()

    def _restart_selected(self) -> None:
        pid = self._get_selected_plugin_id()
        if pid and self.plugin_manager:
            self.plugin_manager.restart_plugin(pid)
            self.refresh_plugins()

    def _save_config(self) -> None:
        pid = self._get_selected_plugin_id()
        k = self.inp_cfg_key.text().strip()
        v = self.inp_cfg_val.text().strip()
        if pid and k and self.plugin_manager:
            self.plugin_manager.config_manager.set_plugin_config(pid, k, v)
            self._on_plugin_selected()
            self.inp_cfg_key.clear()
            self.inp_cfg_val.clear()

    def _save_secret(self) -> None:
        pid = self._get_selected_plugin_id()
        k = self.inp_secret_key.text().strip()
        v = self.inp_secret_val.text().strip()
        if pid and k and v and self.plugin_manager:
            self.plugin_manager.secret_manager.set_secret(pid, k, v)
            QMessageBox.information(self, "Secret Stored", f"Secret '{k}' safely stored for plugin '{pid}'.")
            self.inp_secret_key.clear()
            self.inp_secret_val.clear()

    def _refresh_integrations_text(self) -> None:
        container = self.lifecycle.container if self.lifecycle else None
        lines = [
            "=== Active External Integrations ===",
            f"• Local Media Controller: {'Available' if getattr(container, 'media_provider', None) else 'Offline'}",
            f"• GitHub Cloud Adapter: {'Available' if getattr(container, 'github_provider', None) else 'Offline'}",
            f"• Email Service Adapter: {'Available' if getattr(container, 'email_provider', None) else 'Offline'}",
            f"• Calendar Adapter: {'Available' if getattr(container, 'calendar_provider', None) else 'Offline'}",
            f"• Chat/Discord Adapter: {'Available' if getattr(container, 'chat_provider', None) else 'Offline'}",
            f"• Smart Home Adapter: {'Available' if getattr(container, 'smarthome_provider', None) else 'Offline'}",
            f"• Game Server Adapter: {'Available' if getattr(container, 'gameserver_provider', None) else 'Offline'}",
            f"• Companion Mobile Device Bridge: {'Available' if getattr(container, 'companion_manager', None) else 'Offline'}",
        ]
        self.txt_integrations.setText("\n".join(lines))

    def _pair_companion(self) -> None:
        name = self.inp_pair_name.text().strip() or "Mobile Device"
        if self.companion_manager:
            import uuid
            dev_id = f"dev_{uuid.uuid4().hex[:8]}"
            pin = self.companion_manager.request_pairing(dev_id, name)
            QMessageBox.information(
                self,
                "Companion Pairing PIN",
                f"Pairing initiated for '{name}' (ID: {dev_id}).\n\nEnter PIN on mobile client:\n\n{pin}",
            )
            self.inp_pair_name.clear()
