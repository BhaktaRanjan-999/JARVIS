"""Offline mock Vision provider for deterministic testing, verification, and fallback."""

from collections import deque
from pathlib import Path
import time
from typing import Any, Optional, Union

from app.vision.models import (
    ConfidenceLevel,
    ImageSourceType,
    TextBlock,
    UIElement,
    UIElementType,
    VisionResult,
)
from app.vision.providers.base import BaseVisionProvider


class MockVisionProvider(BaseVisionProvider):
    """Deterministic, configurable mock vision provider supporting all Phase 13 requirements."""

    def __init__(
        self,
        default_description: str = "JARVIS Mock Vision: Active desktop showing terminal and editor windows.",
        default_confidence: float = 0.95,
    ):
        self.default_description = default_description
        self.default_confidence = default_confidence
        self._canned_results: deque[VisionResult] = deque()
        self._injected_error: Optional[Exception] = None
        self._simulate_timeout: bool = False
        self.call_count: int = 0
        self.last_analyzed_path: Optional[str] = None
        self.last_prompt: Optional[str] = None

    @property
    def name(self) -> str:
        return "mock"

    def is_available(self) -> bool:
        return True

    def queue_result(self, result: VisionResult) -> None:
        """Queue a predetermined VisionResult for the next call."""
        self._canned_results.append(result)

    def set_error(self, error: Optional[Exception]) -> None:
        """Inject an exception to be raised on subsequent analysis call."""
        self._injected_error = error

    def set_simulate_timeout(self, simulate: bool = True) -> None:
        """Simulate request timeout."""
        self._simulate_timeout = simulate

    def _check_faults(self) -> Optional[VisionResult]:
        if self._injected_error:
            err = self._injected_error
            self._injected_error = None
            raise err

        if self._simulate_timeout:
            self._simulate_timeout = False
            raise TimeoutError("Vision provider request timed out after 30.0s")

        if self._canned_results:
            return self._canned_results.popleft()

        return None

    def analyze_image(
        self,
        image_path: Union[str, Path],
        prompt: Optional[str] = None,
        **kwargs: Any,
    ) -> VisionResult:
        self.call_count += 1
        self.last_analyzed_path = str(image_path)
        self.last_prompt = prompt

        canned = self._check_faults()
        if canned:
            return canned

        p_str = (prompt or "").lower()

        # Route specialized prompt keywords to appropriate mock behavior
        if "error" in p_str or "fault" in p_str or "crash" in p_str or "fail" in p_str:
            return self.analyze_error(image_path, context=prompt)
        elif "element" in p_str or "button" in p_str or "ui" in p_str or "click" in p_str:
            return self.detect_ui_elements(image_path)
        elif "text" in p_str or "read" in p_str or "ocr" in p_str:
            return self.extract_text(image_path)
        elif "chart" in p_str or "graph" in p_str or "plot" in p_str:
            return self.analyze_chart(image_path)
        elif "document" in p_str or "form" in p_str:
            return self.analyze_document(image_path)

        return self.describe_image(image_path)

    def describe_image(self, image_path: Union[str, Path]) -> VisionResult:
        self.call_count += 1
        self.last_analyzed_path = str(image_path)

        canned = self._check_faults()
        if canned:
            return canned

        return VisionResult(
            success=True,
            description=self.default_description,
            extracted_text=["JARVIS Desktop", "Ready", "Terminal Active"],
            text_blocks=[
                TextBlock(text="JARVIS Desktop", bounding_box=[10, 10, 200, 30], confidence=0.98),
                TextBlock(text="Terminal Active", bounding_box=[50, 100, 400, 130], confidence=0.92),
            ],
            detected_elements=[
                UIElement(id="elem_win_1", type=UIElementType.WINDOW, label="Main Desktop Window", bounding_box=[0, 0, 1920, 1080], confidence=0.95),
                UIElement(id="elem_btn_1", type=UIElementType.BUTTON, label="Close", text="X", bounding_box=[1890, 10, 1910, 30], confidence=0.99, location_hint="top-right"),
            ],
            observations=["Desktop display clear", "Standard 16:9 layout", "No critical alerts visible"],
            confidence=self.default_confidence,
            provider="mock",
            source_type=ImageSourceType.IMAGE_FILE,
            image_path=str(image_path),
        )

    def extract_text(self, image_path: Union[str, Path]) -> VisionResult:
        self.call_count += 1
        self.last_analyzed_path = str(image_path)

        canned = self._check_faults()
        if canned:
            return canned

        lines = [
            "Application Diagnostics:",
            "Status: System operational",
            "Port: 8000 listening",
            "Database: SQLite connected",
        ]

        blocks = [
            TextBlock(text=line, bounding_box=[40, 40 + (i * 24), 380, 40 + (i * 24) + 20], confidence=0.95, language="en")
            for i, line in enumerate(lines)
        ]

        return VisionResult(
            success=True,
            description="Extracted 4 lines of text from image.",
            extracted_text=lines,
            text_blocks=blocks,
            confidence=0.96,
            provider="mock",
            source_type=ImageSourceType.IMAGE_FILE,
            image_path=str(image_path),
        )

    def detect_ui_elements(self, image_path: Union[str, Path]) -> VisionResult:
        self.call_count += 1
        self.last_analyzed_path = str(image_path)

        canned = self._check_faults()
        if canned:
            return canned

        elements = [
            UIElement(id="btn_login", type=UIElementType.BUTTON, label="Login Button", text="Sign In", bounding_box=[500, 400, 620, 440], confidence=0.94, enabled=True, location_hint="center"),
            UIElement(id="input_user", type=UIElementType.INPUT, label="Username Input", text="Enter username...", bounding_box=[500, 320, 750, 360], confidence=0.91, enabled=True, location_hint="center"),
            UIElement(id="input_pass", type=UIElementType.INPUT, label="Password Input", text="••••••••", bounding_box=[500, 365, 750, 395], confidence=0.92, enabled=True, location_hint="center"),
            UIElement(id="chk_remember", type=UIElementType.CHECKBOX, label="Remember Me", text="Remember me", bounding_box=[500, 450, 650, 470], confidence=0.88, enabled=True, location_hint="below-inputs"),
            UIElement(id="link_forgot", type=UIElementType.LINK, label="Forgot Password Link", text="Forgot password?", bounding_box=[680, 450, 800, 470], confidence=0.87, enabled=True, location_hint="below-inputs"),
        ]

        return VisionResult(
            success=True,
            description=f"Detected {len(elements)} UI components (buttons, text inputs, checkboxes, links).",
            detected_elements=elements,
            confidence=0.92,
            provider="mock",
            source_type=ImageSourceType.SCREENSHOT,
            image_path=str(image_path),
        )

    def analyze_screen(
        self,
        screenshot_path: Union[str, Path],
        context: Optional[str] = None,
    ) -> VisionResult:
        self.call_count += 1
        self.last_analyzed_path = str(screenshot_path)

        canned = self._check_faults()
        if canned:
            return canned

        elements = [
            UIElement(id="win_ide", type=UIElementType.WINDOW, label="Visual Studio Code", bounding_box=[0, 0, 1400, 1080], confidence=0.95),
            UIElement(id="win_term", type=UIElementType.WINDOW, label="Windows Terminal", bounding_box=[1400, 0, 1920, 1080], confidence=0.94),
            UIElement(id="btn_run", type=UIElementType.BUTTON, label="Run Tests", text="Run", bounding_box=[20, 40, 80, 70], confidence=0.91, location_hint="toolbar"),
        ]

        return VisionResult(
            success=True,
            description="Active screen shows code editor on left and terminal running server on right.",
            extracted_text=["VS Code - app/main.py", "Terminal: Uvicorn running on http://127.0.0.1:8000"],
            detected_elements=elements,
            observations=["No modal dialogs blocking input", "Dark theme enabled", "CPU and Memory meters normal"],
            confidence=0.93,
            provider="mock",
            source_type=ImageSourceType.SCREENSHOT,
            image_path=str(screenshot_path),
        )

    def analyze_error(
        self,
        image_path: Union[str, Path],
        context: Optional[str] = None,
    ) -> VisionResult:
        self.call_count += 1
        self.last_analyzed_path = str(image_path)

        canned = self._check_faults()
        if canned:
            return canned

        error_lines = [
            "Traceback (most recent call last):",
            "  File \"app/database/connection.py\", line 42, in get_connection",
            "    raise OperationalError(\"database is locked\")",
            "sqlite3.OperationalError: database is locked",
        ]

        elements = [
            UIElement(id="dlg_error", type=UIElementType.DIALOG, label="Error Dialog", text="Database Locked", bounding_box=[450, 300, 950, 600], confidence=0.96, location_hint="center"),
            UIElement(id="btn_retry", type=UIElementType.BUTTON, label="Retry Button", text="Retry", bounding_box=[700, 540, 780, 580], confidence=0.92, location_hint="dialog-bottom"),
            UIElement(id="btn_cancel", type=UIElementType.BUTTON, label="Cancel Button", text="Cancel", bounding_box=[800, 540, 880, 580], confidence=0.92, location_hint="dialog-bottom"),
        ]

        return VisionResult(
            success=True,
            description="Detected an on-screen SQLite OperationalError: database is locked.",
            extracted_text=error_lines,
            detected_elements=elements,
            errors=["sqlite3.OperationalError: database is locked in app/database/connection.py:42"],
            warnings=["Another process holds an active write lock on the database file."],
            observations=[
                "Fault location identified: app/database/connection.py:42",
                "Safe next step: Verify that previous connection transactions committed and closed properly.",
                "Note: Fixes should not be automatically executed without user confirmation.",
            ],
            confidence=0.95,
            provider="mock",
            source_type=ImageSourceType.SCREENSHOT,
            image_path=str(image_path),
            metadata={"error_type": "OperationalError", "file": "app/database/connection.py", "line": 42},
        )

    def analyze_document(self, image_path: Union[str, Path]) -> VisionResult:
        self.call_count += 1
        self.last_analyzed_path = str(image_path)

        canned = self._check_faults()
        if canned:
            return canned

        doc_lines = [
            "PROJECT SPECIFICATION & ARCHITECTURE",
            "Version: 2.1",
            "1. Introduction and Objectives",
            "This document describes the core requirements for the system architecture.",
        ]

        return VisionResult(
            success=True,
            description="Structured document with title, version header, and numbered sections.",
            extracted_text=doc_lines,
            observations=["Document orientation normal", "Clear contrast", "Language: English"],
            confidence=0.91,
            provider="mock",
            source_type=ImageSourceType.IMAGE_FILE,
            image_path=str(image_path),
        )

    def analyze_chart(self, image_path: Union[str, Path]) -> VisionResult:
        self.call_count += 1
        self.last_analyzed_path = str(image_path)

        canned = self._check_faults()
        if canned:
            return canned

        return VisionResult(
            success=True,
            description="Bar chart showing monthly server response latencies. Average latency is 45ms with an outlier peak of 120ms in August.",
            extracted_text=["Server Latency (ms)", "Jan: 42ms", "Aug: 120ms", "Sep: 44ms"],
            observations=["X-Axis: Months", "Y-Axis: Milliseconds", "Overall trend is steady with one spike"],
            confidence=0.88,
            provider="mock",
            source_type=ImageSourceType.IMAGE_FILE,
            image_path=str(image_path),
        )
