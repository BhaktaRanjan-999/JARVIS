"""Browser and webpage visual analysis integration for Phase 13."""

from pathlib import Path
from typing import Any, Optional, Union

from app.logging import get_logger
from app.vision.models import ImageSourceType, VisionResult
from app.vision.privacy import VisionPrivacyProtector
from app.vision.screen_analyzer import ScreenAnalyzer

logger = get_logger("vision.browser_vision")


class BrowserVisionService:
    """Provides visual inspection of browser pages, login forms, and web errors."""

    def __init__(
        self,
        screen_analyzer: ScreenAnalyzer,
        privacy_protector: Optional[VisionPrivacyProtector] = None,
        browser_manager: Optional[Any] = None,
    ):
        self.screen_analyzer = screen_analyzer
        self.privacy_protector = privacy_protector or VisionPrivacyProtector()
        self.browser_manager = browser_manager

    def analyze_webpage_view(
        self,
        image_path: Optional[Union[str, Path]] = None,
        context: Optional[str] = None,
        cleanup_after: bool = False,
    ) -> VisionResult:
        """Analyze current browser display or provided screenshot safely."""
        path = Path(image_path) if image_path else self.screen_analyzer.capture_screenshot()

        try:
            prompt = (
                f"Analyze this browser webpage view. Context: {context or 'Web inspection'}. "
                "Identify page layout, headings, main content, visible error banners, forms, and interactive buttons. "
                "Do NOT log or extract passwords, authentication cookies, or session tokens."
            )

            result = self.screen_analyzer.vision_provider.analyze_image(path, prompt=prompt)
            result.source_type = ImageSourceType.BROWSER
            result.image_path = str(path)

            # Scrub any inadvertent web credentials or tokens
            redacted = self.privacy_protector.redact_vision_result(result)
            return redacted

        finally:
            if cleanup_after:
                self.screen_analyzer.input_handler.cleanup_temp_file(path)
