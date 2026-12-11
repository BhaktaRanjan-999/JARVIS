"""Management dialog for developer workspace, project analysis, testing, and Git."""

from pathlib import Path
from typing import TYPE_CHECKING, Optional

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog,
    QFileDialog,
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

logger = get_logger("ui.developer")


class DeveloperManagerDialog(QDialog):
    """Management dialog providing graphical control over developer workspaces and coding operations."""

    def __init__(self, lifecycle: Optional["ApplicationLifecycle"] = None, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.lifecycle = lifecycle
        container = lifecycle.container if lifecycle else None

        self.workspace_manager = getattr(container, "workspace_manager", None)
        self.code_reader = getattr(container, "code_reader", None)
        self.code_editor = getattr(container, "code_editor", None)
        self.terminal = getattr(container, "controlled_terminal", None)
        self.test_runner = getattr(container, "test_runner", None)
        self.git_manager = getattr(container, "git_manager", None)
        self.analyzer = getattr(container, "project_analyzer", None)

        self.setWindowTitle("JARVIS - Developer Workspace & Coding Agent")
        self.resize(920, 620)
        self._apply_styling()
        self._init_ui()
        self.refresh_all()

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
                background-color: #202738;
                color: #cbd5e1;
                border: 1px solid #323d54;
                border-radius: 4px;
                padding: 6px 12px;
                font-weight: 500;
            }
            QPushButton:hover {
                background-color: #2b354d;
                border-color: #4da3ff;
            }
            QPushButton#primaryBtn {
                background-color: #1a56db;
                color: #ffffff;
                border: none;
            }
            QPushButton#primaryBtn:hover {
                background-color: #2563eb;
            }
            QLineEdit, QTextEdit {
                background-color: #1a1f2b;
                color: #f1f5f9;
                border: 1px solid #2a3346;
                border-radius: 4px;
                padding: 6px;
            }
            QTableWidget {
                background-color: #151922;
                gridline-color: #232b3b;
                border: 1px solid #232b3b;
                color: #e2e8f0;
            }
            QHeaderView::section {
                background-color: #1e2432;
                color: #94a3b8;
                border: 1px solid #283245;
                padding: 4px;
                font-weight: bold;
            }
        """)

    def _init_ui(self) -> None:
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(16, 16, 16, 16)
        main_layout.setSpacing(12)

        # Header bar
        header_layout = QHBoxLayout()
        self.lbl_ws_name = QLabel("<b>Workspace:</b> None")
        self.lbl_ws_name.setStyleSheet("font-size: 15px; color: #4da3ff;")
        self.lbl_ws_type = QLabel("Type: Unknown")
        self.lbl_ws_type.setStyleSheet("color: #94a3b8;")
        self.lbl_git_branch = QLabel("Git: Detached")
        self.lbl_git_branch.setStyleSheet("color: #10b981;")

        btn_open = QPushButton("Open Folder...")
        btn_open.clicked.connect(self._on_choose_folder)
        btn_refresh = QPushButton("Refresh")
        btn_refresh.clicked.connect(self.refresh_all)

        header_layout.addWidget(self.lbl_ws_name)
        header_layout.addWidget(self.lbl_ws_type)
        header_layout.addWidget(self.lbl_git_branch)
        header_layout.addStretch()
        header_layout.addWidget(btn_open)
        header_layout.addWidget(btn_refresh)
        main_layout.addLayout(header_layout)

        # Tab widget
        self.tabs = QTabWidget()
        self.tab_overview = QWidget()
        self.tab_search = QWidget()
        self.tab_tests = QWidget()
        self.tab_git = QWidget()

        self._setup_overview_tab()
        self._setup_search_tab()
        self._setup_tests_tab()
        self._setup_git_tab()

        self.tabs.addTab(self.tab_overview, "Architecture & Overview")
        self.tabs.addTab(self.tab_search, "Code Search")
        self.tabs.addTab(self.tab_tests, "Test Runner")
        self.tabs.addTab(self.tab_git, "Git Status & Diff")

        main_layout.addWidget(self.tabs)

    def _setup_overview_tab(self) -> None:
        layout = QVBoxLayout(self.tab_overview)
        btn_analyze = QPushButton("Analyze Project Architecture")
        btn_analyze.setObjectName("primaryBtn")
        btn_analyze.clicked.connect(self._on_analyze)

        self.txt_summary = QTextEdit()
        self.txt_summary.setReadOnly(True)
        self.txt_summary.setPlaceholderText("Click 'Analyze Project Architecture' to generate architecture summary...")

        layout.addWidget(btn_analyze)
        layout.addWidget(self.txt_summary)

    def _setup_search_tab(self) -> None:
        layout = QVBoxLayout(self.tab_search)
        search_bar = QHBoxLayout()

        self.txt_query = QLineEdit()
        self.txt_query.setPlaceholderText("Search source code (e.g. 'def authenticate', 'JWT_SECRET', 'routes')...")
        self.txt_query.returnPressed.connect(self._on_search)

        btn_search = QPushButton("Search")
        btn_search.clicked.connect(self._on_search)

        search_bar.addWidget(self.txt_query)
        search_bar.addWidget(btn_search)
        layout.addLayout(search_bar)

        self.tbl_results = QTableWidget(0, 3)
        self.tbl_results.setHorizontalHeaderLabels(["File", "Line", "Snippet"])
        self.tbl_results.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeToContents)
        self.tbl_results.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeToContents)
        self.tbl_results.horizontalHeader().setSectionResizeMode(2, QHeaderView.Stretch)
        layout.addWidget(self.tbl_results)

    def _setup_tests_tab(self) -> None:
        layout = QVBoxLayout(self.tab_tests)
        ctrl_bar = QHBoxLayout()

        self.lbl_test_status = QLabel("Test Status: Idle")
        btn_run = QPushButton("Run Tests")
        btn_run.setObjectName("primaryBtn")
        btn_run.clicked.connect(self._on_run_tests)

        ctrl_bar.addWidget(self.lbl_test_status)
        ctrl_bar.addStretch()
        ctrl_bar.addWidget(btn_run)
        layout.addLayout(ctrl_bar)

        self.txt_test_output = QTextEdit()
        self.txt_test_output.setReadOnly(True)
        self.txt_test_output.setFontFamily("Consolas")
        layout.addWidget(self.txt_test_output)

    def _setup_git_tab(self) -> None:
        layout = QVBoxLayout(self.tab_git)
        git_bar = QHBoxLayout()

        self.lbl_git_summary = QLabel("Git: Status pending...")
        btn_git_refresh = QPushButton("Refresh Git")
        btn_git_refresh.clicked.connect(self._on_refresh_git)

        git_bar.addWidget(self.lbl_git_summary)
        git_bar.addStretch()
        git_bar.addWidget(btn_git_refresh)
        layout.addLayout(git_bar)

        self.txt_git_diff = QTextEdit()
        self.txt_git_diff.setReadOnly(True)
        self.txt_git_diff.setFontFamily("Consolas")
        self.txt_git_diff.setPlaceholderText("No changes or diff to display.")
        layout.addWidget(self.txt_git_diff)

    def refresh_all(self) -> None:
        if not self.workspace_manager or not self.workspace_manager.active_workspace:
            self.lbl_ws_name.setText("<b>Workspace:</b> None Selected")
            self.lbl_ws_type.setText("Type: Unknown")
            self.lbl_git_branch.setText("Git: N/A")
            return

        ws = self.workspace_manager.active_workspace
        self.lbl_ws_name.setText(f"<b>Workspace:</b> {ws.name}")
        self.lbl_ws_type.setText(f"Type: {ws.project_type.value.upper()}")

        if self.git_manager:
            status = self.git_manager.get_status()
            if status.get("is_git"):
                self.lbl_git_branch.setText(f"Branch: {status.get('branch', 'unknown')}")
                self.lbl_git_summary.setText(status.get("summary", "Git ready"))
            else:
                self.lbl_git_branch.setText("Not a Git repo")
                self.lbl_git_summary.setText("Directory is not a Git repository.")

    def _on_choose_folder(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "Select Project Folder")
        if folder and self.workspace_manager:
            try:
                ws = self.workspace_manager.open_workspace(folder)
                self.refresh_all()
                self._on_analyze()
            except Exception as e:
                QMessageBox.critical(self, "Error Opening Workspace", str(e))

    def _on_analyze(self) -> None:
        if not self.analyzer:
            return
        try:
            analysis = self.analyzer.analyze_project()
            self.txt_summary.setMarkdown(analysis.get("summary_markdown", ""))
        except Exception as e:
            self.txt_summary.setText(f"Analysis failed: {e}")

    def _on_search(self) -> None:
        query = self.txt_query.text().strip()
        if not query or not self.code_reader:
            return

        try:
            matches = self.code_reader.search_code(query=query, max_results=50)
            self.tbl_results.setRowCount(len(matches))
            for i, m in enumerate(matches):
                self.tbl_results.setItem(i, 0, QTableWidgetItem(m.file_path))
                self.tbl_results.setItem(i, 1, QTableWidgetItem(str(m.line_number)))
                self.tbl_results.setItem(i, 2, QTableWidgetItem(m.line_content))
        except Exception as e:
            QMessageBox.warning(self, "Search Error", str(e))

    def _on_run_tests(self) -> None:
        if not self.test_runner:
            return
        self.lbl_test_status.setText("Running tests...")
        try:
            res = self.test_runner.run_tests()
            self.lbl_test_status.setText(res.summary)
            self.txt_test_output.setText(res.raw_output)
        except Exception as e:
            self.lbl_test_status.setText("Test Run Failed")
            self.txt_test_output.setText(str(e))

    def _on_refresh_git(self) -> None:
        if not self.git_manager:
            return
        try:
            status = self.git_manager.get_status()
            self.lbl_git_summary.setText(status.get("summary", "Git Status"))
            diff = self.git_manager.get_diff()
            self.txt_git_diff.setText(diff if diff.strip() else "(Working tree clean)")
        except Exception as e:
            self.txt_git_diff.setText(f"Git error: {e}")
