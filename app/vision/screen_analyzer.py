"""Screen analysis service coordinating screenshots, OCR, UI element detection, and visual reasoning."""

from pathlib import Path
from typing import Any, Optional, Union
from PIL import Image

from app.config.settings import VisionSettings
from app.logging import get_logger
from app.vision.input_handler import ImageInputHandler
from app.vision.models import ImageSourceType, TextBlock, UIElement, VisionResult
from app.vision.ocr.base import BaseOCRProvider
from app.vision.privacy import VisionPrivacyProtector
from app.vision.providers.base import BaseVisionProvider

logger = get_logger("vision.screen_analyzer")


class ScreenAnalyzer:
    """Orchestrates screen captures, format validation, OCR extraction, and visual analysis."""

    def __init__(
        self,
        vision_provider: BaseVisionProvider,
        ocr_provider: BaseOCRProvider,
        input_handler: Optional[ImageInputHandler] = None,
        privacy_protector: Optional[VisionPrivacyProtector] = None,
        settings: Optional[VisionSettings] = None,
    ):
        self.vision_provider = vision_provider
        self.ocr_provider = ocr_provider
        self.input_handler = input_handler or ImageInputHandler(settings)
        self.privacy_protector = privacy_protector or VisionPrivacyProtector()
        self.settings = settings or VisionSettings()

    def capture_screenshot(
        self,
        bbox: Optional[list[int]] = None,
        all_screens: bool = True,
    ) -> Path:
        """Capture active screen and return temporary PNG file path."""
        image = None
        bbox_tuple = tuple(bbox) if bbox and len(bbox) == 4 else None

        try:
            from PIL import ImageGrab
            if bbox_tuple:
                image = ImageGrab.grab(bbox=bbox_tuple, all_screens=all_screens)
            else:
                image = ImageGrab.grab(all_screens=all_screens)
        except Exception as e:
            logger.warning(f"PIL ImageGrab capture failed: {e}. Generating simulated capture.", event="grab_fallback")

        if image is None:
            # Fallback simulated capture for headless environments
            from PIL import ImageDraw
            w, h = (1920, 1080) if not bbox_tuple else (bbox_tuple[2] - bbox_tuple[0], bbox_tuple[3] - bbox_tuple[1])
            image = Image.new("RGB", (max(10, w), max(10, h)), color=(24, 28, 36))
            draw = ImageDraw.Draw(image)
            draw.text((30, 30), "JARVIS Screen Analysis Capture", fill=(240, 240, 240))

        return self.input_handler.save_temp_image(image, prefix="screen_capture")

    def analyze_screen(
        self,
        screenshot_path: Optional[Union[str, Path]] = None,
        context: Optional[str] = None,
        bbox: Optional[list[int]] = None,
        cleanup_after: bool = False,
    ) -> VisionResult:
        """Capture or receive screenshot and perform comprehensive visual analysis."""
        path = Path(screenshot_path) if screenshot_path else self.capture_screenshot(bbox=bbox)

        try:
            _, _ = self.input_handler.validate_and_load_file(path)

            # 1. Vision reasoning
            result = self.vision_provider.analyze_screen(path, context=context)
            result.source_type = ImageSourceType.SCREENSHOT
            result.image_path = str(path)

            # 2. OCR text extraction if not already populated
            if not result.extracted_text and self.ocr_provider.is_available():
                try:
                    ocr_blocks = self.ocr_provider.extract_text_blocks(path)
                    if ocr_blocks:
                        result.text_blocks = ocr_blocks
                        result.extracted_text = [b.text for b in ocr_blocks]
                except Exception as ocr_err:
                    logger.debug(f"OCR pass error during screen analysis: {ocr_err}")

            # 3. Apply privacy & secret redaction
            redacted_result = self.privacy_protector.redact_vision_result(result)
            return redacted_result

        finally:
            if cleanup_after:
                self.input_handler.cleanup_temp_file(path)

    def extract_screen_text(
        self,
        screenshot_path: Optional[Union[str, Path]] = None,
        bbox: Optional[list[int]] = None,
        cleanup_after: bool = False,
    ) -> VisionResult:
        """Perform dedicated OCR extraction on current screen or specified screenshot."""
        path = Path(screenshot_path) if screenshot_path else self.capture_screenshot(bbox=bbox)

        try:
            _, _ = self.input_handler.validate_and_load_file(path)

            # Extract via OCR provider
            raw_text = self.ocr_provider.extract_text(path)
            blocks = self.ocr_provider.extract_text_blocks(path)
            lines = [line.strip() for line in raw_text.splitlines() if line.strip()]

            res = VisionResult(
                success=True,
                description=f"Extracted {len(lines)} lines of text from screen.",
                extracted_text=lines,
                text_blocks=blocks,
                confidence=0.92,
                provider=self.ocr_provider.name,
                source_type=ImageSourceType.SCREENSHOT,
                image_path=str(path),
            )
            return self.privacy_protector.redact_vision_result(res)

        finally:
            if cleanup_after:
                self.input_handler.cleanup_temp_file(path)

    def detect_screen_elements(
        self,
        screenshot_path: Optional[Union[str, Path]] = None,
        bbox: Optional[list[int]] = None,
        cleanup_after: bool = False,
    ) -> VisionResult:
        """Visually identify and classify UI elements on screen (strictly descriptive)."""
        path = Path(screenshot_path) if screenshot_path else self.capture_screenshot(bbox=bbox)

        try:
            _, _ = self.input_handler.validate_and_load_file(path)
            res = self.vision_provider.detect_ui_elements(path)
            res.source_type = ImageSourceType.SCREENSHOT
            res.image_path = str(path)
            return self.privacy_protector.redact_vision_result(res)

        finally:
            if cleanup_after:
                self.input_handler.cleanup_temp_file(path)

    def analyze_local_image(
        self,
        image_path: Union[str, Path],
        prompt: Optional[str] = None,
    ) -> VisionResult:
        """Analyze a user-specified local image file with format and size validation."""
        path, _ = self.input_handler.validate_and_load_file(image_path)
        res = self.vision_provider.analyze_image(path, prompt=prompt)
        res.source_type = ImageSourceType.IMAGE_FILE
        res.image_path = str(path)
        return self.privacy_protector.redact_vision_result(res)
