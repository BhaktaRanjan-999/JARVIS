"""PySide6 Management Dialog for Vision, Screen Understanding, and OCR (Phase 13)."""

from pathlib import Path
from typing import TYPE_CHECKING, Optional

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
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

logger = get_logger("ui.vision")


class VisionManagerDialog(QDialog):
    """Management dialog providing graphical inspection for screen analysis, OCR, and visual UI element detection."""

    def __init__(self, lifecycle: Optional["ApplicationLifecycle"] = None, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.lifecycle = lifecycle
        container = lifecycle.container if lifecycle else None

        self.screen_analyzer = getattr(container, "screen_analyzer", None)
        self.visual_error_analyzer = getattr(container, "visual_error_analyzer", None)
        self.vision_provider = getattr(container, "vision_provider", None)
        self.ocr_provider = getattr(container, "ocr_provider", None)
        self.input_handler = getattr(container, "vision_input_handler", None)
        self.camera_service = getattr(container, "camera_service", None)

        self.setWindowTitle("JARVIS - Vision & Screen Understanding")
        self.resize(920, 620)
        self._apply_styling()
        self._init_ui()
        self.refresh_status()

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
                padding: 6px 14px;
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
                padding: 8px;
                font-family: 'Consolas', 'Courier New', monospace;
            }
            QTableWidget {
                background-color: #151922;
                border: 1px solid #252c3d;
                gridline-color: #252c3d;
                color: #e2e8f0;
            }
            QHeaderView::section {
                background-color: #1d2331;
                color: #94a3b8;
                padding: 6px;
                border: 1px solid #252c3d;
                font-weight: 600;
            }
        """)

    def _init_ui(self) -> None:
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(14, 14, 14, 14)
        main_layout.setSpacing(10)

        # Header bar
        header_layout = QHBoxLayout()
        title_lbl = QLabel("<h2>Vision & Screen Understanding</h2>", self)
        title_lbl.setStyleSheet("color: #4da3ff; margin: 0; font-weight: bold;")
        header_layout.addWidget(title_lbl)

        header_layout.addStretch()

        self.lbl_provider_badge = QLabel("Provider: Mock | OCR: Ready", self)
        self.lbl_provider_badge.setStyleSheet(
            "background-color: #1a2234; color: #38bdf8; padding: 4px 10px; border-radius: 4px; font-weight: bold;"
        )
        header_layout.addWidget(self.lbl_provider_badge)
        main_layout.addLayout(header_layout)

        # Tab Widget
        self.tabs = QTabWidget(self)
        self.tab_analysis = QWidget()
        self.tab_ocr = QWidget()
        self.tab_elements = QWidget()
        self.tab_privacy = QWidget()

        self.tabs.addTab(self.tab_analysis, "Screen & Image Analysis")
        self.tabs.addTab(self.tab_ocr, "OCR Text Extractor")
        self.tabs.addTab(self.tab_elements, "Detected UI Elements")
        self.tabs.addTab(self.tab_privacy, "Privacy & Security Policy")

        self._build_analysis_tab()
        self._build_ocr_tab()
        self._build_elements_tab()
        self._build_privacy_tab()

        main_layout.addWidget(self.tabs)

    # =========================================================================
    # Tab 1: Screen & Image Analysis
    # =========================================================================
    def _build_analysis_tab(self) -> None:
        layout = QVBoxLayout(self.tab_analysis)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(10)

        # Action Buttons Row
        btn_bar = QHBoxLayout()

        btn_analyze_screen = QPushButton("Capture & Analyze Screen", self.tab_analysis)
        btn_analyze_screen.setObjectName("primaryBtn")
        btn_analyze_screen.clicked.connect(self._on_analyze_screen)
        btn_bar.addWidget(btn_analyze_screen)

        btn_inspect_error = QPushButton("Inspect Active Error", self.tab_analysis)
        btn_inspect_error.clicked.connect(self._on_inspect_error)
        btn_bar.addWidget(btn_inspect_error)

        btn_analyze_clip = QPushButton("Analyze Clipboard Image", self.tab_analysis)
        btn_analyze_clip.clicked.connect(self._on_analyze_clipboard)
        btn_bar.addWidget(btn_analyze_clip)

        btn_open_file = QPushButton("Select Image File...", self.tab_analysis)
        btn_open_file.clicked.connect(self._on_select_file)
        btn_bar.addWidget(btn_open_file)

        btn_bar.addStretch()
        layout.addLayout(btn_bar)

        # Details display
        self.lbl_analysis_meta = QLabel("Status: Standby. Ready for analysis.", self.tab_analysis)
        self.lbl_analysis_meta.setStyleSheet("color: #94a3b8; font-style: italic;")
        layout.addWidget(self.lbl_analysis_meta)

        self.txt_analysis_result = QTextEdit(self.tab_analysis)
        self.txt_analysis_result.setReadOnly(True)
        self.txt_analysis_result.setPlaceholderText("Analysis results, observations, and error diagnostics will appear here...")
        layout.addWidget(self.txt_analysis_result)

    # =========================================================================
    # Tab 2: OCR Text Extractor
    # =========================================================================
    def _build_ocr_tab(self) -> None:
        layout = QVBoxLayout(self.tab_ocr)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(10)

        top_bar = QHBoxLayout()
        btn_ocr_screen = QPushButton("Extract Text from Screen", self.tab_ocr)
        btn_ocr_screen.setObjectName("primaryBtn")
        btn_ocr_screen.clicked.connect(self._on_ocr_screen)
        top_bar.addWidget(btn_ocr_screen)

        btn_copy_text = QPushButton("Copy Text to Clipboard", self.tab_ocr)
        btn_copy_text.clicked.connect(self._on_copy_ocr_text)
        top_bar.addWidget(btn_copy_text)

        top_bar.addStretch()
        self.lbl_ocr_count = QLabel("Extracted Lines: 0", self.tab_ocr)
        self.lbl_ocr_count.setStyleSheet("color: #94a3b8;")
        top_bar.addWidget(self.lbl_ocr_count)
        layout.addLayout(top_bar)

        self.txt_ocr_output = QTextEdit(self.tab_ocr)
        self.txt_ocr_output.setReadOnly(True)
        self.txt_ocr_output.setPlaceholderText("Extracted optical character recognition text will appear here...")
        layout.addWidget(self.txt_ocr_output)

    # =========================================================================
    # Tab 3: Detected UI Elements
    # =========================================================================
    def _build_elements_tab(self) -> None:
        layout = QVBoxLayout(self.tab_elements)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(10)

        top_bar = QHBoxLayout()
        btn_detect = QPushButton("Detect UI Elements on Screen", self.tab_elements)
        btn_detect.setObjectName("primaryBtn")
        btn_detect.clicked.connect(self._on_detect_elements)
        top_bar.addWidget(btn_detect)

        notice_lbl = QLabel("(Descriptive only — autonomous clicks are strictly blocked)", self.tab_elements)
        notice_lbl.setStyleSheet("color: #eab308; font-size: 11px;")
        top_bar.addWidget(notice_lbl)

        top_bar.addStretch()
        layout.addLayout(top_bar)

        self.tbl_elements = QTableWidget(self.tab_elements)
        self.tbl_elements.setColumnCount(5)
        self.tbl_elements.setHorizontalHeaderLabels(["ID", "Type", "Label / Text", "Confidence", "Bounding Box"])
        self.tbl_elements.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        self.tbl_elements.horizontalHeader().setStretchLastSection(True)
        layout.addWidget(self.tbl_elements)

    # =========================================================================
    # Tab 4: Privacy & Security Policy
    # =========================================================================
    def _build_privacy_tab(self) -> None:
        layout = QVBoxLayout(self.tab_privacy)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(12)

        info_box = QTextEdit(self.tab_privacy)
        info_box.setReadOnly(True)
        info_box.setHtml("""
            <h3 style="color: #38bdf8;">JARVIS Vision Security & Privacy Safeguards</h3>
            <ul>
                <li><b>Zero Permanent Storage:</b> Screenshots and vision frames are stored temporarily in <code>data/temp_vision/</code> and automatically cleaned up.</li>
                <li><b>No Memory Poisoning:</b> Visual contents are never permanently committed to long-term memory repositories without explicit user instruction.</li>
                <li><b>Automated Secret Redaction:</b> API keys (OpenAI, GitHub, AWS), private keys, passwords, and tokens are scrubbed from visual text before logging or synthesis.</li>
                <li><b>No Autonomous Clicking:</b> Detected UI elements are strictly descriptive. JARVIS cannot autonomously click coordinates; interactions require the existing controlled permission workflow.</li>
                <li><b>Cloud Transmission Guard:</b> Images are processed locally/offline by default. External cloud transmission requires explicit <code>external_provider_permission=true</code>.</li>
                <li><b>Camera Privacy:</b> Webcam/camera hardware access is disabled by default and requires explicit user enablement and SENSITIVE permission authorization.</li>
            </ul>
        """)
        layout.addWidget(info_box)

    # =========================================================================
    # Actions & Handlers
    # =========================================================================
    def refresh_status(self) -> None:
        """Update provider badges and status labels."""
        p_name = self.vision_provider.name if self.vision_provider else "Not configured"
        ocr_name = self.ocr_provider.name if self.ocr_provider else "Not configured"
        self.lbl_provider_badge.setText(f"Vision: {p_name.upper()} | OCR: {ocr_name.upper()}")

    def _on_analyze_screen(self) -> None:
        if not self.screen_analyzer:
            QMessageBox.warning(self, "Unavailable", "Screen analyzer service is not initialized.")
            return

        try:
            self.lbl_analysis_meta.setText("Capturing and analyzing active screen...")
            QApplication.processEvents()
            result = self.screen_analyzer.analyze_screen()
            self.txt_analysis_result.setText(result.format_summary())
            self.lbl_analysis_meta.setText(f"Screen analyzed ({result.confidence_level.value}) | Provider: {result.provider}")
        except Exception as e:
            QMessageBox.critical(self, "Error", f"Failed analyzing screen: {e}")

    def _on_inspect_error(self) -> None:
        if not self.visual_error_analyzer:
            QMessageBox.warning(self, "Unavailable", "Visual error analyzer is not initialized.")
            return

        try:
            self.lbl_analysis_meta.setText("Inspecting on-screen errors and correlating with workspace...")
            QApplication.processEvents()
            result = self.visual_error_analyzer.analyze_error_screenshot()
            self.txt_analysis_result.setText(result.format_summary())
            self.lbl_analysis_meta.setText(f"Error Diagnostic complete | Errors found: {len(result.errors)}")
        except Exception as e:
            QMessageBox.critical(self, "Error", f"Failed inspecting error: {e}")

    def _on_analyze_clipboard(self) -> None:
        if not self.screen_analyzer:
            return

        try:
            clip_path = self.screen_analyzer.input_handler.grab_clipboard_image()
            if not clip_path:
                QMessageBox.information(self, "Clipboard", "No image data found on clipboard.")
                return

            self.lbl_analysis_meta.setText("Analyzing clipboard bitmap...")
            QApplication.processEvents()
            result = self.screen_analyzer.analyze_local_image(clip_path)
            self.screen_analyzer.input_handler.cleanup_temp_file(clip_path)
            self.txt_analysis_result.setText(result.format_summary())
            self.lbl_analysis_meta.setText("Clipboard image analyzed successfully.")
        except Exception as e:
            QMessageBox.critical(self, "Error", f"Failed analyzing clipboard image: {e}")

    def _on_select_file(self) -> None:
        if not self.screen_analyzer:
            return

        file_path, _ = QFileDialog.getOpenFileName(
            self,
            "Select Image for Analysis",
            "",
            "Image Files (*.png *.jpg *.jpeg *.webp *.bmp)",
        )
        if not file_path:
            return

        try:
            self.lbl_analysis_meta.setText(f"Analyzing {Path(file_path).name}...")
            QApplication.processEvents()
            result = self.screen_analyzer.analyze_local_image(file_path)
            self.txt_analysis_result.setText(result.format_summary())
            self.lbl_analysis_meta.setText(f"File analyzed: {Path(file_path).name}")
        except Exception as e:
            QMessageBox.critical(self, "Error", f"Failed analyzing image file: {e}")

    def _on_ocr_screen(self) -> None:
        if not self.screen_analyzer:
            return

        try:
            result = self.screen_analyzer.extract_screen_text()
            full_text = result.get_full_text()
            self.txt_ocr_output.setText(full_text)
            self.lbl_ocr_count.setText(f"Extracted Lines: {len(result.extracted_text)}")
        except Exception as e:
            QMessageBox.critical(self, "Error", f"OCR extraction failed: {e}")

    def _on_copy_ocr_text(self) -> None:
        text = self.txt_ocr_output.toPlainText()
        if text:
            QApplication.clipboard().setText(text)
            QMessageBox.information(self, "Copied", "Extracted text copied to clipboard.")

    def _on_detect_elements(self) -> None:
        if not self.screen_analyzer:
            return

        try:
            result = self.screen_analyzer.detect_screen_elements()
            elements = result.detected_elements
            self.tbl_elements.setRowCount(len(elements))

            for row, elem in enumerate(elements):
                self.tbl_elements.setItem(row, 0, QTableWidgetItem(elem.id))
                self.tbl_elements.setItem(row, 1, QTableWidgetItem(elem.type.value))
                self.tbl_elements.setItem(row, 2, QTableWidgetItem(elem.label or elem.text or "-"))
                self.tbl_elements.setItem(row, 3, QTableWidgetItem(f"{elem.confidence:.2f}"))
                bbox_str = str(elem.bounding_box) if elem.bounding_box else "-"
                self.tbl_elements.setItem(row, 4, QTableWidgetItem(bbox_str))

        except Exception as e:
            QMessageBox.critical(self, "Error", f"UI element detection failed: {e}")
