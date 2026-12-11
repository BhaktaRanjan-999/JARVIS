"""Camera and webcam foundation architecture with strict privacy guards for Phase 13.

Always-on surveillance is strictly prohibited.
Camera capture is disabled by default and requires explicit user enablement,
visible state indication, and SENSITIVE permission authorization.
"""

from pathlib import Path
from typing import Optional
from PIL import Image

from app.config.settings import VisionSettings
from app.logging import get_logger
from app.vision.input_handler import ImageInputHandler
from app.vision.models import ImageSourceType, VisionResult
from app.vision.providers.base import BaseVisionProvider

logger = get_logger("vision.camera")


class CameraDisabledError(PermissionError):
    """Raised when camera capture is requested while camera is disabled in settings."""
    pass


class CameraService:
    """Bounded, safe camera service for explicit on-demand frame capture."""

    # In-memory mock frame for offline testing
    _test_camera_image: Optional[Image.Image] = None

    def __init__(
        self,
        vision_provider: BaseVisionProvider,
        input_handler: Optional[ImageInputHandler] = None,
        settings: Optional[VisionSettings] = None,
    ):
        self.vision_provider = vision_provider
        self.input_handler = input_handler or ImageInputHandler(settings)
        self.settings = settings or VisionSettings()
        self.is_capturing: bool = False

    @property
    def is_enabled(self) -> bool:
        """Whether camera capabilities have been explicitly authorized in configuration."""
        return bool(self.settings.camera_enabled)

    @classmethod
    def set_test_camera_image(cls, img: Optional[Image.Image]) -> None:
        """Inject simulated camera image for testing."""
        cls._test_camera_image = img

    def capture_frame(self, prompt: Optional[str] = None) -> VisionResult:
        """Capture a single explicit frame with user authorization.

        Never runs as an autonomous background loop.
        """
        if not self.is_enabled:
            raise CameraDisabledError(
                "Camera capture is disabled by security policy. "
                "Webcam access requires explicit setting JARVIS_VISION__CAMERA_ENABLED=true."
            )

        self.is_capturing = True
        logger.info("Camera activated for single on-demand visual capture.", event="camera_activated")

        try:
            # 1. Acquire single frame
            image = None
            if self._test_camera_image is not None:
                image = self._test_camera_image
            else:
                # Simulated camera capture fallback for headless / standard desktops
                from PIL import ImageDraw
                image = Image.new("RGB", (1280, 720), color=(15, 23, 42))
                draw = ImageDraw.Draw(image)
                draw.text((40, 40), "JARVIS Authorized Single Camera Frame", fill=(255, 255, 255))

            # 2. Save to temporary location
            temp_path = self.input_handler.save_temp_image(image, prefix="camera_frame")

            # 3. Analyze frame with configured vision provider
            user_prompt = prompt or "Describe the scene visible in this camera frame."
            result = self.vision_provider.analyze_image(temp_path, prompt=user_prompt)
            result.source_type = ImageSourceType.CAMERA
            result.image_path = str(temp_path)

            return result

        finally:
            self.is_capturing = False
            logger.info("Camera deactivated.", event="camera_deactivated")
