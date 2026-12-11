"""Specialized error analysis and developer agent visual diagnostic integration for Phase 13."""

from pathlib import Path
import re
from typing import Any, Optional, Union

from app.logging import get_logger
from app.vision.models import ImageSourceType, VisionResult
from app.vision.privacy import VisionPrivacyProtector
from app.vision.providers.base import BaseVisionProvider
from app.vision.screen_analyzer import ScreenAnalyzer

logger = get_logger("vision.error_analyzer")


class VisualErrorAnalyzer:
    """Detects, inspects, and explains technical errors visible on screen or in screenshots."""

    # Traceback regex pattern matching: File "path/to/file.py", line 123
    TRACEBACK_FILE_LINE = re.compile(r'File\s+["\']([^"\']+)["\'],\s+line\s+(\d+)', re.IGNORECASE)
    # Common exception names
    EXCEPTION_PATTERN = re.compile(r'\b([A-Z][a-zA-Z0-9]*(?:Error|Exception|Fault|Warning))\b:\s*(.+)')

    def __init__(
        self,
        screen_analyzer: ScreenAnalyzer,
        vision_provider: BaseVisionProvider,
        workspace_manager: Optional[Any] = None,
        code_reader: Optional[Any] = None,
        project_analyzer: Optional[Any] = None,
        privacy_protector: Optional[VisionPrivacyProtector] = None,
    ):
        self.screen_analyzer = screen_analyzer
        self.vision_provider = vision_provider
        self.workspace_manager = workspace_manager
        self.code_reader = code_reader
        self.project_analyzer = project_analyzer
        self.privacy_protector = privacy_protector or VisionPrivacyProtector()

    def analyze_error_screenshot(
        self,
        screenshot_path: Optional[Union[str, Path]] = None,
        context: Optional[str] = None,
        cleanup_after: bool = False,
    ) -> VisionResult:
        """Capture screen or inspect screenshot, extract error information, and correlate with project context."""
        path = Path(screenshot_path) if screenshot_path else self.screen_analyzer.capture_screenshot()

        try:
            # 1. Vision provider error analysis
            result = self.vision_provider.analyze_error(path, context=context)
            result.source_type = ImageSourceType.SCREENSHOT
            result.image_path = str(path)

            # 2. Extract OCR text if missing
            if not result.extracted_text and self.screen_analyzer.ocr_provider.is_available():
                try:
                    ocr_blocks = self.screen_analyzer.ocr_provider.extract_text_blocks(path)
                    result.extracted_text = [b.text for b in ocr_blocks]
                    result.text_blocks = ocr_blocks
                except Exception as ocr_err:
                    logger.debug(f"OCR pass error in error analyzer: {ocr_err}")

            full_text = "\n".join(result.extracted_text)

            # 3. Detect file and line number in text
            detected_file = None
            detected_line = None
            match = self.TRACEBACK_FILE_LINE.search(full_text)
            if match:
                detected_file = match.group(1).replace("\\", "/")
                detected_line = int(match.group(2))
                result.metadata["fault_file"] = detected_file
                result.metadata["fault_line"] = detected_line

            # Detect exception type and message
            exc_match = self.EXCEPTION_PATTERN.search(full_text)
            if exc_match:
                exc_type = exc_match.group(1)
                exc_msg = exc_match.group(2)
                result.metadata["exception_type"] = exc_type
                result.metadata["exception_message"] = exc_msg
                if not result.errors:
                    result.errors.append(f"{exc_type}: {exc_msg}")

            # 4. Integrate with Phase 12 Developer Agent if active workspace exists
            if self.workspace_manager and self.workspace_manager.active_workspace and detected_file:
                self._correlate_with_workspace(result, detected_file, detected_line)

            # Ensure safe next steps notice is present
            if not any("do not automatically execute" in obs.lower() for obs in result.observations):
                result.observations.append(
                    "Safety Boundary: Fixes are not executed automatically. "
                    "Review proposed fixes and apply them using Phase 12 developer tools with user confirmation."
                )

            return self.privacy_protector.redact_vision_result(result)

        finally:
            if cleanup_after:
                self.screen_analyzer.input_handler.cleanup_temp_file(path)

    def _correlate_with_workspace(
        self,
        result: VisionResult,
        detected_file: str,
        detected_line: Optional[int],
    ) -> None:
        """Enrich visual error report with local codebase source snippet from Phase 12 developer agent."""
        try:
            ws_root = self.workspace_manager.active_workspace.root_path
            # Check if file exists relative to workspace or matches filename
            target_path = None
            candidate_p = (ws_root / detected_file).resolve()
            if candidate_p.exists() and candidate_p.is_file():
                target_path = candidate_p
            else:
                # Search by basename
                fname = Path(detected_file).name
                for p in ws_root.rglob(fname):
                    if p.is_file() and not any(part.startswith(".") for part in p.parts):
                        target_path = p
                        break

            if target_path and self.code_reader:
                line_no = detected_line or 1
                start_l = max(1, line_no - 4)
                end_l = line_no + 4
                snippet = self.code_reader.read_file(
                    target_path,
                    start_line=start_l,
                    end_line=end_l,
                )
                rel_path = target_path.relative_to(ws_root)
                result.observations.append(
                    f"Correlated Workspace File: '{rel_path}' around line {line_no}:\n{snippet}"
                )
                result.metadata["workspace_correlated"] = True
                result.metadata["workspace_file"] = str(rel_path)

        except Exception as e:
            logger.debug(f"Workspace correlation skipped: {e}")
